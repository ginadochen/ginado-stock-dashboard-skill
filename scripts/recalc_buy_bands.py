#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""买入区间复算与换锚审计（方案 C）。

规则与实例的 config/buy-bands.yaml › method 段同源：**改规则先改 yaml，再改这里**。

    d    = max(0, (主锚分位 - 50) / 100) * safety_factor + base_margin
    上沿 = 基准价 * (1 - d)                      ← 基准价，不是现价
    下沿 = max(上沿 * 0.92, 52周低点)             ← 52 周低点 < 上沿
           上沿 * 0.92                           ← 52 周低点 >= 上沿（防倒挂）

换锚（基准价滚动）触发条件，任一满足：

    1) 距 band_base_as_of 已超过 base_max_trade_days（默认 20）个交易日
    2) |最新收盘价 / 基准价 - 1| > base_max_drift（默认 0.10）

只认**收盘档**快照；盘中 / 盘前 / 集合竞价一律排除，否则区间会随盘中波动天天换锚。

两个刻意设计，都踩过坑：

- 下沿托底用的 52 周低点取**锚定日**的值（bands.<code>.low_52w_at_anchor），
  不取最新快照。否则股价一创新低，下沿就跟着下移，区间永远追着价格跑 ——
  那正是方案 C 要消除的形态。
- 只做计算与诊断，**不写回配置**。buy-bands.yaml 含人工注释与 change_log，
  程序回写会破坏结构；确认结果后手工改 yaml，再跑本脚本校验。

用法：

    python scripts/recalc_buy_bands.py --root <实例目录>
    python scripts/recalc_buy_bands.py --root <实例目录> --json
    python scripts/recalc_buy_bands.py --root <实例目录> --strict   # 不一致时退出码 1
    python scripts/recalc_buy_bands.py --self-test                  # 不需要实例
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from common import (add_root_arg, require_root, resolve_root, instance_paths,
                    load_yaml, load_json)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def as_date(text) -> date | None:
    """从 '2026-11-10 收盘' / '2026-11-10' 里取日期。"""
    if not text:
        return None
    try:
        return date.fromisoformat(str(text).strip().split()[0])
    except ValueError:
        return None


def is_close_snapshot(as_of) -> bool:
    """是否收盘档快照。盘中快照的 as_of 常带「非收盘」，只判「收盘」会误读。"""
    s = str(as_of or "")
    if not s or "收盘" not in s:
        return False
    return not any(k in s for k in ("非收盘", "盘中", "盘前", "集合竞价"))


def is_mixed_close_snapshot(snap) -> bool:
    """混合档：同一份快照里 A 股已收盘、港股仍在交易（15:00 档的常态）。

    这类快照的 as_of 一定带「盘中」，会被 is_close_snapshot 整份排除。后果是：
    15:00 档用 A 股收盘价完成了换锚，审计却拿前一交易日的收盘价复算，必然报
    「不一致 1 只」——配置没错，是审计看不见今天。

    判据不复用 as_of 文案，改看结构字段：price_type=mixed 且 A 市场为 close。
    文案会随档位改写，结构字段才是稳定的。
    """
    if str((snap or {}).get("price_type") or "") != "mixed":
        return False
    pbm = (snap or {}).get("price_type_by_market") or {}
    # 兼容两种形态：{"A": "close"} 与 ["A", "HK"]。后者等于「两个市场都同态」，
    # 不该被当成 A 股收盘，故只在 dict 形态下取 A 的状态。
    if not isinstance(pbm, dict):
        return False
    return str(pbm.get("A") or "") == "close"


def quote_is_close(snap, quote) -> bool:
    """该快照里这只票的价能否当收盘价用。

    混合档只放行 quote 级 price_type=close 的标的（A 股），港股仍是盘中价不得入审计。
    """
    if not is_mixed_close_snapshot(snap):
        return True
    return str((quote or {}).get("price_type") or "") == "close"


def parse_band(v) -> list[float] | None:
    """band 可能是 [lo, hi]，也可能是 "[lo, hi]" 字符串（零依赖 YAML 解析器的产物）。"""
    if isinstance(v, (list, tuple)) and len(v) == 2:
        try:
            return [float(v[0]), float(v[1])]
        except (TypeError, ValueError):
            return None
    s = str(v or "").strip().strip("[]")
    if not s:
        return None
    parts = [p.strip() for p in s.split(",")]
    if len(parts) != 2:
        return None
    try:
        return [float(parts[0]), float(parts[1])]
    except ValueError:
        return None


def _pct_from(val, key: str) -> float | None:
    """估值分位：兼容扁平 `pe_percentile` 与嵌套 `pe.percentile` 两种 schema。"""
    if not isinstance(val, dict):
        return None
    flat = val.get(f"{key}_percentile")
    if isinstance(flat, (int, float)):
        return float(flat)
    node = val.get(key)
    if isinstance(node, dict) and isinstance(node.get("percentile"), (int, float)):
        return float(node["percentile"])
    return None


def anchor_percentile(entry, val) -> float | None:
    """主锚分位。锚名含 PB → PB 分位；含股息 → 股息率分位；其余按 PE。"""
    a = str(entry.get("anchor") or "")
    if "PB" in a.upper():
        return _pct_from(val, "pb")
    if "股息" in a:
        return _pct_from(val, "dividend_yield")
    if "PE" in a.upper():
        return _pct_from(val, "pe")
    for key in ("pe", "pb", "dividend_yield"):
        got = _pct_from(val, key)
        if got is not None:
            return got
    return None


def compute(base: float, d: float, low52: float | None):
    """返回 (下沿, 上沿, 下沿来源说明)。"""
    upper = base * (1 - d)
    floor = upper * 0.92
    if low52 is None:
        lower, src = floor, "上沿×0.92（无 52 周低点）"
    elif low52 >= upper:
        lower, src = floor, "上沿×0.92（52 周低点高于上沿，托底失效防倒挂）"
    elif low52 <= floor:
        lower, src = floor, "上沿×0.92（高于 52 周低点）"
    else:
        lower, src = low52, "52 周低点托底"
    return round(lower, 2), round(upper, 2), src


def band_rule(cfg) -> tuple[int, float, float, float]:
    """读换锚阈值与折让系数。method 可为嵌套 dict，也可为扁平字符串（旧实例）。"""
    m = cfg.get("method")
    m = m if isinstance(m, dict) else {}
    r = m.get("base_price_rule")
    r = r if isinstance(r, dict) else m
    days = r.get("base_max_trade_days", cfg.get("base_max_trade_days", 20))
    drift = r.get("base_max_drift", cfg.get("base_max_drift", 0.10))
    sf = m.get("safety_factor", cfg.get("safety_factor", 0.30))
    bm = m.get("base_margin", cfg.get("base_margin", 0.03))
    return int(days), float(drift), float(sf), float(bm)


# ---------------------------------------------------------------------------
# Snapshot scan
# ---------------------------------------------------------------------------

def scan_snapshots(root):
    """返回 (最新快照 dict, 收盘档 [(日期, 快照)] 升序)。

    存整份快照而不是只存 quotes：混合档的判定要读快照级 price_type_by_market，
    只留 quotes 会在 latest_close 里丢掉这个信息。
    """
    snaps = []
    for path in (root / "data").glob("*/*/quotes.json"):
        try:
            d = load_json(path)
        except Exception:
            continue
        snaps.append((path.parent.name, d))
    snaps.sort(key=lambda x: x[0])
    closes = []
    for day, d in snaps:
        if not (is_close_snapshot(d.get("as_of")) or is_mixed_close_snapshot(d)):
            continue
        try:
            closes.append((date.fromisoformat(day), d))
        except ValueError:
            continue
    return (snaps[-1][1] if snaps else {}), closes


def latest_close(closes, code):
    """最近一个可用收盘价及其日期。混合档只认 A 股 close 口径的标的。"""
    for day, snap in reversed(closes):
        q = (snap.get("quotes") or {}).get(code) or {}
        px = q.get("price")
        if px and quote_is_close(snap, q):
            return float(px), day
    return None, None


def count_trade_days(closes, since) -> int:
    """base 之后已发生的交易日数。以本地收盘档快照为日历，缺档会低估。"""
    return sum(1 for day, _ in closes if since and day > since)


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------

def audit(root):
    P = instance_paths(root)
    cfg = load_yaml(P["config"] / "buy-bands.yaml")
    max_days, max_drift, sf, bm = band_rule(cfg)

    latest_snap, closes = scan_snapshots(root)
    quotes = latest_snap.get("quotes") or {}

    # 最新估值分位：按 as_of 排序取最新（不按目录名，同名快照里 as_of 才是事实）
    val_map, val_asof, best = {}, None, None
    for path in (root / "data").glob("*/*/valuation.json"):
        try:
            d = load_json(path)
        except Exception:
            continue
        key = str(d.get("as_of") or "")
        if best is None or key >= best[0]:
            best = (key, d)
    if best:
        val_map = best[1].get("percentiles_10y") or {}
        val_asof = best[1].get("as_of")

    rows = []
    for code, e in (cfg.get("bands") or {}).items():
        e = e or {}
        band_cfg = parse_band(e.get("band"))
        if band_cfg is None:
            continue
        base = e.get("band_base_price")
        base_txt = e.get("band_base_as_of")
        if base is None:
            # 绝不回退到 last_price：那会让基准价跟着行情漂移，是方案 C 修掉的隐性 bug。
            rows.append({
                "code": code, "name": e.get("name"), "error":
                "缺 band_base_price（不能用 last_price 回退，否则基准价随行情漂移）",
            })
            continue
        base = float(base)
        base_asof = as_date(base_txt)

        px, px_day = latest_close(closes, code)
        if px is None:
            px = (quotes.get(code) or {}).get("price")
            px = float(px) if px else None
            px_day = None

        drift = (px / base - 1) if (px and base) else None
        days = count_trade_days(closes, base_asof)
        reasons = []
        if base_asof is None:
            reasons.append("缺 band_base_as_of，无法判定有效期")
        elif days > max_days:
            reasons.append(f"基准价已 {days} 个交易日（>{max_days}）")
        if drift is not None and abs(drift) > max_drift:
            reasons.append(f"收盘价偏离 {drift*100:+.1f}%（>{max_drift*100:.0f}%）")

        pct_old = e.get("anchor_percentile")
        pct_new = anchor_percentile(e, val_map.get(code))
        if pct_new is None:
            pct_new = pct_old
        d_new = (max(0, (float(pct_new) - 50) / 100) * sf + bm
                 if pct_new is not None else None)
        d_old = (max(0, (float(pct_old) - 50) / 100) * sf + bm
                 if pct_old is not None else None)

        new_base = px if (reasons and px) else base
        _q = quotes.get(code) or {}
        # 快照字段名有 low_52w（本包契约）与 low_52week（部分实例）两种写法
        low52_latest = _q.get("low_52w", _q.get("low_52week"))
        low52_anchor = e.get("low_52w_at_anchor")
        low52 = low52_anchor if low52_anchor is not None else low52_latest

        if d_new is None:
            rows.append({
                "code": code, "name": e.get("name"), "error":
                "缺 anchor_percentile 且估值分位不可得，无法复算（应先补分位或标 reference）",
            })
            continue

        lo_new, up_new, src = compute(new_base, d_new, low52)
        lo_old, up_old, _ = compute(base, d_old if d_old is not None else d_new, low52)

        cur = (quotes.get(code) or {}).get("price")
        cur = float(cur) if cur else None
        rows.append({
            "code": code,
            "name": e.get("name"),
            "base": base,
            "base_asof": str(base_asof) if base_asof else None,
            "close": px,
            "close_day": str(px_day) if px_day else None,
            "trade_days": days,
            "drift_pct": round(drift * 100, 2) if drift is not None else None,
            "rebase": bool(reasons),
            "rebase_reason": "；".join(reasons),
            "anchor": e.get("anchor"),
            "pct_old": pct_old,
            "pct_new": pct_new,
            "d_old": round(d_old, 4) if d_old is not None else None,
            "d_new": round(d_new, 4),
            "low52": low52,
            "low52_anchor": low52_anchor,
            "low52_latest": low52_latest,
            "band_old": [lo_old, up_old],
            "band_cfg": band_cfg,
            "band_new": [lo_new, up_new],
            "lower_src": src,
            "price": cur,
            "in_band_new": bool(cur and lo_new <= cur <= up_new),
            "below_new": bool(cur and cur < lo_new),
        })

    return {"valuation_as_of": val_asof, "rule": {
        "base_max_trade_days": max_days, "base_max_drift": max_drift,
        "safety_factor": sf, "base_margin": bm}, "rows": rows}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def render(res) -> str:
    rule = res["rule"]
    rows = res["rows"]
    out = [f"估值快照 as_of={res['valuation_as_of'] or '—'}｜"
           f"换锚阈值 {rule['base_max_trade_days']} 交易日 / 偏离 {rule['base_max_drift']*100:.0f}%｜"
           f"d = max(0,(分位-50)/100)×{rule['safety_factor']}+{rule['base_margin']}", ""]
    ok = [r for r in rows if "error" not in r]
    bad = [r for r in rows if "error" in r]
    if ok:
        head = (f"{'名称':<8}{'基准价':>9}{'收盘':>9}{'偏离':>8}{'交易日':>7}{'换锚':>5}"
                f"{'分位(旧→新)':>18}{'区间(配置)':>20}{'区间(复算)':>20}{'现价':>8}{'状态':>10}")
        out += [head, "-" * len(head)]
    for r in ok:
        state = ("在区间内" if r["in_band_new"]
                 else ("跌破下沿" if r["below_new"] else "高于上沿"))
        old_pct = r["pct_old"]
        pcts = (f"{float(old_pct):.2f}→{float(r['pct_new']):.2f}"
                if old_pct is not None else f"—→{float(r['pct_new']):.2f}")
        cfg_txt = f"[{r['band_cfg'][0]:.2f}, {r['band_cfg'][1]:.2f}]"
        new_txt = f"[{r['band_new'][0]:.2f}, {r['band_new'][1]:.2f}]"
        out.append(f"{str(r['name'] or r['code'])[:4]:<8}{r['base']:>9.2f}"
                   f"{(r['close'] or 0):>9.2f}{(r['drift_pct'] or 0):>7.1f}%"
                   f"{r['trade_days']:>7}{'是' if r['rebase'] else '否':>5}"
                   f"{pcts:>18}{cfg_txt:>20}{new_txt:>20}"
                   f"{(r['price'] or 0):>8.2f}{state:>10}")
        if r["rebase"]:
            out.append(f"{'':8}└ 换锚触发：{r['rebase_reason']}；"
                       f"新基准价 {r['close']}（{r['close_day'] or '—'} 收盘）")
        out.append(f"{'':8}└ 下沿来源：{r['lower_src']}｜52 周低（锚定日）"
                   f"{r['low52_anchor'] if r['low52_anchor'] is not None else '缺档→用最新'} "
                   f"／最新 {r['low52_latest']}"
                   + ("　⚠ 锚定后已创新低：区间按规则冻结、不随之下移，换锚时才采用新低"
                      if (r["low52_anchor"] is not None and r["low52_latest"] is not None
                          and float(r["low52_latest"]) < float(r["low52_anchor"])) else ""))
    for r in bad:
        out.append(f"{str(r['name'] or r['code'])[:4]:<8}✗ {r['error']}")
    diff = [r for r in ok if r["band_new"] != [round(x, 2) for x in r["band_cfg"]]]
    out.append("")
    out.append(f"配置与复算不一致：{len(diff)} 只"
               + ("" if not diff else "（" + "、".join(str(r["name"] or r["code"]) for r in diff) + "）"))
    if bad:
        out.append(f"无法复算：{len(bad)} 只（见上方 ✗，属配置缺字段，不是数值不一致）")
    out.append("本脚本只读；确认后手工改 config/buy-bands.yaml，再跑一次校验。")
    return "\n".join(out)


def self_test() -> None:
    # 52 周低点落在区间内 → 托底
    assert compute(100, 0.03, 95) == (95.0, 97.0, "52 周低点托底"), compute(100, 0.03, 95)
    # 52 周低点高于上沿 → 防倒挂，退回 上沿×0.92
    assert compute(100, 0.03, 98) == (89.24, 97.0,
                                     "上沿×0.92（52 周低点高于上沿，托底失效防倒挂）")
    # 无 52 周低点
    assert compute(100, 0.03, None) == (89.24, 97.0, "上沿×0.92（无 52 周低点）")
    # 52 周低点低于 上沿×0.92
    assert compute(100, 0.03, 50) == (89.24, 97.0, "上沿×0.92（高于 52 周低点）")
    assert parse_band("[5.5, 6.1]") == [5.5, 6.1]
    assert parse_band([5.5, 6.1]) == [5.5, 6.1]
    assert parse_band("[]") is None
    assert str(as_date("2026-01-05 收盘")) == "2026-01-05"
    assert as_date("收盘") is None
    assert is_close_snapshot("2026-01-05 16:00 收盘")
    assert not is_close_snapshot("2026-01-05 10:00 盘中 · 非收盘价")
    assert not is_close_snapshot("2026-01-05 09:20 盘前 · 集合竞价参考价（非成交价）")
    # 混合档：as_of 带「盘中」本看不见，靠结构字段救回来
    _mixed = {"price_type": "mixed",
              "price_type_by_market": {"A": "close", "HK": "intraday"}}
    _plain = {"price_type": "close",
              "price_type_by_market": {"A": "close", "HK": "close"}}
    assert not is_close_snapshot("2026-01-06 15:00 盘中 · A 股已收盘、港股交易中")
    assert is_mixed_close_snapshot(_mixed)
    assert not is_mixed_close_snapshot(_plain)
    # 形态漂移防护：by_market 写成列表时不得误判成 A 股收盘
    assert not is_mixed_close_snapshot(
        {"price_type": "mixed", "price_type_by_market": ["A", "HK"]})
    # 混合档放行 A 股 close、拦住港股 intraday
    assert quote_is_close(_mixed, {"price_type": "close"})
    assert not quote_is_close(_mixed, {"price_type": "intraday"})
    assert not quote_is_close(_mixed, {})
    # 非混合档一律放行，行为必须与改动前逐字一致
    assert quote_is_close(_plain, {})
    assert quote_is_close({}, {"price_type": "intraday"})
    # 换锚阈值与系数必须来自配置，不得写死在代码里
    assert band_rule({}) == (20, 0.10, 0.30, 0.03)
    assert band_rule({"method": {"base_price_rule": {
        "base_max_trade_days": 15, "base_max_drift": 0.08},
        "safety_factor": 0.25, "base_margin": 0.02}}) == (15, 0.08, 0.25, 0.02)
    print("recalc_buy_bands.py self-test OK")


def main() -> None:
    ap = argparse.ArgumentParser(description="复算买入区间与换锚审计（只读）")
    add_root_arg(ap, required=False)
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--strict", action="store_true", help="存在不一致或缺字段时退出码 1")
    ap.add_argument("--self-test", action="store_true", help="纯函数自检，不需要实例")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return

    require_root(ap, args)
    root = resolve_root(args)
    res = audit(root)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(render(res))

    if args.strict:
        rows = res["rows"]
        diff = [r for r in rows if "error" not in r
                and r["band_new"] != [round(x, 2) for x in r["band_cfg"]]]
        bad = [r for r in rows if "error" in r]
        if diff or bad:
            sys.exit(1)


if __name__ == "__main__":
    main()
