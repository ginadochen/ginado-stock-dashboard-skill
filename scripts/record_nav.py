"""Write one daily NAV snapshot under --root, with auto-calc and chained TWR unit NAV.

两种模式：
1. 自动模式（默认，推荐）：不传 --total-assets。脚本直接读取指定日收盘确认快照
   data/YYYY-MM/<date>/quotes.json 与 config/portfolio.yaml 自算市值和总资产，
   避免 Agent 口算后传错数：
     持仓市值 = sum(各持仓 shares × 当日收盘价 × 该币种汇率)
     总资产   = 现金 + 持仓市值
     汇率     = --fx-rate > 收盘快照 fx_hkdcny（dict 或数值）> portfolio.yaml fx.rate
     现金     = --cash-override（仅当日确认值，不改底账）> account.cash_total_cny > account.available
   非收盘快照（盘中 / 盘前 / 集合竞价）拒绝写入。
2. 手工模式（向后兼容）：显式传 --total-assets（可选 --cash / --position-value）。

TWR 单位净值：--cashflow 传当日净入金（入金为正、出金为负，默认 0）。
  单位净值_t = 链首以来各日 [(总资产_i − 净入金_i) / 总资产_{i-1}] 连乘（链首 = 1.0）。
  存钱/取钱不再扭曲收益曲线。同日重跑幂等（只取 date < 当日的历史 nav.json 重建链）。
本脚本不调用 MCP；账户数值不打印到终端正文，只写实例内 data/ 下的 nav.json。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path

from common import add_root_arg, require_root, resolve_root, load_yaml, load_json, now_iso

CLOSE_TOKENS = ("收盘",)
NON_CLOSE_HINTS = ("非收盘", "盘中", "盘前", "集合竞价")


def parse_benchmarks(items):
    out = {}
    for item in items or []:
        key, sep, val = item.partition("=")
        if not sep:
            raise SystemExit(f"invalid --benchmark, expected CODE=VALUE, got: {item}")
        try:
            out[key.strip()] = float(val)
        except ValueError:
            raise SystemExit(f"benchmark value must be numeric: {item}")
    return out


def is_close_doc(doc: dict) -> bool:
    if str(doc.get("price_type") or "").lower() == "close":
        return True
    asof = str(doc.get("as_of") or "")
    return any(k in asof for k in CLOSE_TOKENS) and not any(h in asof for h in NON_CLOSE_HINTS)


def is_close_quote(snap: dict, q: dict) -> bool:
    pt = str(q.get("price_type") or "").lower()
    if pt == "close":
        return True
    if pt in ("intraday", "preopen_auction", "mixed"):
        return False
    return is_close_doc(snap)


def extract_hkd_fx(snap: dict | None, pf_fx: float, cli_fx: float | None = None):
    """港币参考汇率：(rate, 来源说明)。仅对 trade_currency == HKD 的持仓使用；CNY 恒为 1。"""
    if cli_fx is not None:
        return float(cli_fx), f"--fx-rate explicit {float(cli_fx):.5f}"
    if snap:
        raw = snap.get("fx_hkdcny")
        if isinstance(raw, dict):
            val = raw.get("rate") or raw.get("price")
            if val:
                return float(val), f"snapshot fx_hkdcny ({raw.get('as_of') or snap.get('as_of') or ''})"
        elif isinstance(raw, (int, float)) and raw:
            return float(raw), f"snapshot fx_hkdcny ({snap.get('as_of') or ''})"
    return float(pf_fx), f"portfolio.yaml fx.rate fallback ({float(pf_fx):.5f})"


def load_close_snapshot(root: Path, date_str: str) -> dict:
    p = root / "data" / date_str[:7] / date_str / "quotes.json"
    if not p.exists():
        raise SystemExit(f"quotes snapshot not found: {p} (nav.json NOT written)")
    snap = load_json(p)
    if not is_close_doc(snap):
        raise SystemExit(f"{date_str} quotes.json is not a confirmed close snapshot "
                         f"(as_of={snap.get('as_of')}); refusing to record close NAV")
    return snap


def compute_auto_account(root: Path, date_str: str, fx_cli=None, cash_override=None):
    pf = load_yaml(root / "config" / "portfolio.yaml")
    snap = load_close_snapshot(root, date_str)
    acct = pf.get("account") or {}
    fx_obj = pf.get("fx") or {}
    pf_fx = float(fx_obj.get("rate") or 1.0)
    fx, fx_src = extract_hkd_fx(snap, pf_fx, fx_cli)

    raw_cash = acct.get("cash_total_cny")
    if raw_cash is None:
        raw_cash = acct.get("available")
    if raw_cash is None:
        raise SystemExit("portfolio.yaml account 缺少 cash_total_cny / available，"
                         "无法自动取现金；请传 --cash-override 或改用手工模式")
    base_cash = float(raw_cash)
    if cash_override is not None:
        cash = round(float(cash_override), 2)
        cash_src = f"--cash-override confirmed ({base_cash:.2f} in portfolio.yaml unchanged)"
    else:
        cash = round(base_cash, 2)
        cash_src = f"portfolio.yaml cash/available (as_of={pf.get('as_of')})"

    mv_total, px_map = 0.0, {}
    quotes = snap.get("quotes") or {}
    for h in pf.get("holdings") or []:
        code = h.get("code")
        q = quotes.get(code) or {}
        if not is_close_quote(snap, q) or not q.get("price"):
            raise SystemExit(f"holding {code} has no confirmed close price in {date_str} snapshot")
        ccy = str(h.get("trade_currency") or ("HKD" if str(code).lower().startswith("hk") else "CNY")).upper()
        rate = fx if ccy == "HKD" else 1.0
        px = float(q["price"])
        px_map[code] = px
        mv_total += round(float(h["shares"]) * px * rate, 2)
    position_value = round(mv_total, 2)
    total_assets = round(cash + position_value, 2)
    return total_assets, cash, position_value, fx_src, cash_src, {"fx_hkd": fx, "prices": px_map}


def compute_unit_nav_chain(root: Path, date_str: str, total_assets: float, cashflow: float):
    """返回 (当日单位净值, 上日总资产, 当日投资盈亏估算)。链首单位净值 = 1.0。"""
    prev_points = []
    for p in root.glob("data/*/*/nav.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        d_day = str(d.get("date") or "")
        if d_day and d_day < date_str and d.get("total_assets_cny"):
            prev_points.append((d_day, float(d["total_assets_cny"]), float(d.get("cashflow_cny") or 0.0)))
    prev_points.sort(key=lambda x: x[0])
    if not prev_points:
        return 1.0, None, None
    u = 1.0
    for i in range(1, len(prev_points)):
        prev_total = prev_points[i - 1][1]
        cur_total, cf = prev_points[i][1], prev_points[i][2]
        if prev_total > 0:
            u *= (cur_total - cf) / prev_total
    prev_total_last = prev_points[-1][1]
    day_pnl_est = round(total_assets - prev_total_last - cashflow, 2)
    u_today = u * (total_assets - cashflow) / prev_total_last if prev_total_last > 0 else u
    return round(u_today, 6), prev_total_last, day_pnl_est


def atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp-nav")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def run_record(root: Path, date_str: str, total_assets=None, cash=None, position_value=None,
               day_pnl=None, benchmarks=None, currency="CNY", source=None, demo=False,
               cashflow=0.0, fx_rate=None, cash_override=None) -> dict:
    dt.date.fromisoformat(date_str)
    fx_src, cash_src, calc_info = "manual", "manual --cash", None
    if total_assets is None:
        total_assets, cash, position_value, fx_src, cash_src, calc_info = compute_auto_account(
            root, date_str, fx_rate, cash_override)
        mode_src = source or "record_nav.py auto (close quotes + portfolio.yaml)"
        method_mode = ("总资产与持仓市值由 record_nav.py 按持仓 shares × 收盘快照价 × 汇率 + 现金自算，非模型口算；"
                       f"港币汇率口径：{fx_src}；现金口径：{cash_src}。")
    else:
        total_assets = float(total_assets)
        cash = float(cash or 0.0)
        position_value = float(position_value or 0.0)
        mode_src = source or "manual"
        method_mode = "总资产/现金/市值来自显式手工传参。"

    cashflow = float(cashflow or 0.0)
    unit_nav, _prev_total, pnl_est = compute_unit_nav_chain(root, date_str, total_assets, cashflow)
    day_pnl_final = round(float(day_pnl), 2) if day_pnl is not None else (
        pnl_est if pnl_est is not None else 0.0)

    out_file = root / "data" / date_str[:7] / date_str / "nav.json"
    first_written = now_iso()
    if out_file.exists():
        try:
            prev = json.loads(out_file.read_text(encoding="utf-8"))
            first_written = prev.get("first_written_at", first_written)
        except (OSError, ValueError):
            pass

    payload = {
        "source": "demo-fixture" if demo else mode_src,
        "as_of": f"{date_str} 收盘",
        "currency": currency,
        "date": date_str,
        "total_assets_cny": round(total_assets, 2),
        "cash_cny": round(cash, 2),
        "position_value_cny": round(position_value, 2),
        "day_pnl_cny": day_pnl_final,
        "cashflow_cny": round(cashflow, 2),
        "unit_nav": unit_nav,
        "benchmarks": benchmarks or {},
        "method_note": (method_mode + "链式 TWR 单位净值（链首=1.0）：单位净值_t = 单位净值_{t-1} × "
                        "(总资产_t − 当日净入金_t) / 总资产_{t-1}，入金/出金不扭曲收益曲线；"
                        "当日投资盈亏 = 总资产_t − 上日总资产 − 净入金_t。净值曲线建议积累 ≥10 个交易日后展示。"),
        "first_written_at": first_written,
        "updated_at": now_iso(),
    }
    if demo:
        payload["demo"] = True
    if calc_info:
        payload["calc_detail"] = calc_info
    atomic_write_json(out_file, payload)
    return payload


def self_test() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "config").mkdir(parents=True)
        (root / "config" / "portfolio.yaml").write_text(
            "as_of: 2026-12-28\n"
            "account:\n  available: 80000\n"
            "fx:\n  rate: 0.8515\n"
            "holdings:\n"
            "  - code: hk00388\n    shares: 50\n    trade_currency: HKD\n"
            "  - code: sh601398\n    shares: 50\n    trade_currency: CNY\n",
            encoding="utf-8")
        for d_str, px, px_a, fx_snap, ptype in [
            ("2026-12-29", 400.0, 6.0, None, "close"),
            ("2026-12-30", 440.0, 6.2, 0.85, "close"),
            ("2026-12-31", 460.0, 6.4, 0.85, "intraday"),
        ]:
            d = root / "data" / d_str[:7] / d_str
            d.mkdir(parents=True, exist_ok=True)
            doc = {"as_of": f"{d_str} 收盘" if ptype == "close" else f"{d_str} 盘中",
                   "price_type": ptype,
                   "quotes": {
                       "hk00388": {"price": px, "price_type": ptype},
                       "sh601398": {"price": px_a, "price_type": ptype},
                   }}
            if fx_snap:
                doc["fx_hkdcny"] = {"price": fx_snap, "as_of": f"{d_str} 收盘"}
            (d / "quotes.json").write_text(json.dumps(doc), encoding="utf-8")

        # Day 1: mv = 50*400*0.8515 + 50*6 = 17030+300 = 17330 → total 97330
        r1 = run_record(root, "2026-12-29")
        mv1 = round(round(50 * 400.0 * 0.8515, 2) + 50 * 6.0, 2)
        assert r1["cash_cny"] == 80000 and r1["position_value_cny"] == mv1
        assert abs(r1["total_assets_cny"] - (80000 + mv1)) < 0.01 and r1["unit_nav"] == 1.0
        # Day 2: fx 用快照 0.85，mv = 50*440*0.85 + 50*6.2 = 18700+310 = 19010；入金 20000
        r2 = run_record(root, "2026-12-30", cashflow=20000)
        assert r2["cash_cny"] == 80000 and r2["position_value_cny"] == 19010
        assert abs(r2["total_assets_cny"] - 99010) < 0.01
        assert abs(r2["day_pnl_cny"] - (99010 - 20000 - (80000 + mv1))) < 0.01
        assert abs(r2["unit_nav"] - ((99010 - 20000) / (80000 + mv1))) < 1e-5
        # cash-override 只改当次现金，不改底账，且不带入金现金流时幂等
        r2b = run_record(root, "2026-12-30", cash_override=90000)
        assert r2b["cash_cny"] == 90000 and r2b["cashflow_cny"] == 0.0
        r2c = run_record(root, "2026-12-30", cashflow=20000)
        assert r2c["total_assets_cny"] == r2["total_assets_cny"] and abs(r2c["unit_nav"] - r2["unit_nav"]) < 1e-9
        # 非收盘快照拒绝写入且不生成文件
        try:
            run_record(root, "2026-12-31")
            raise AssertionError("intraday snapshot must be rejected")
        except SystemExit:
            assert not (root / "data/2026-12/2026-12-31/nav.json").exists()
        # 手工模式兼容 + 链式单位净值延续：当前落盘的上一日是 r2c(总资产 99010)；
        # 新一日入金 10000、总资产变为 109010（投资零收益）→ 单位净值严格不变、投资盈亏为 0
        r3 = run_record(root, "2027-01-04", total_assets=99010 + 10000,
                        cash=90000, position_value=19010, cashflow=10000)
        assert abs(r3["unit_nav"] - r2["unit_nav"]) < 1e-9 and r3["day_pnl_cny"] == 0.0
    print("record_nav.py self-test OK")


def main() -> None:
    ap = argparse.ArgumentParser(description="写入每日账户净值快照（默认脚本自算并计算 TWR 单位净值）")
    add_root_arg(ap, required=False)
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="YYYY-MM-DD (trading day)")
    ap.add_argument("--total-assets", type=float, help="手工模式才传；不传则由脚本按收盘快照自算")
    ap.add_argument("--cash", type=float, help="手工模式现金（自动模式请用 --cash-override）")
    ap.add_argument("--position-value", type=float, help="手工模式持仓市值")
    ap.add_argument("--day-pnl", type=float, help="当日投资盈亏（默认按 总资产差 − 净入金 计算）")
    ap.add_argument("--cashflow", type=float, default=0.0, help="当日净入金（入金正、出金负，默认 0）")
    ap.add_argument("--fx-rate", type=float, help="显式港币参考汇率（默认快照 fx_hkdcny → portfolio fx.rate）")
    ap.add_argument("--cash-override", type=float, help="确认的当日现金总额（不修改 portfolio.yaml）")
    ap.add_argument("--benchmark", action="append", default=[], help="CODE=VALUE, repeatable")
    ap.add_argument("--currency", default="CNY")
    ap.add_argument("--source", default=None)
    ap.add_argument("--demo", action="store_true", help="mark snapshot as fictional demo data")
    ap.add_argument("--self-test", action="store_true", help="run unit tests in a temp directory")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return

    require_root(ap, args)
    date_str = args.date
    if len(date_str) != 10 or date_str[4] != "-" or date_str[7] != "-":
        raise SystemExit("--date must be YYYY-MM-DD")

    root = resolve_root(args)
    payload = run_record(
        root, date_str,
        total_assets=args.total_assets, cash=args.cash, position_value=args.position_value,
        day_pnl=args.day_pnl, benchmarks=parse_benchmarks(args.benchmark),
        currency=args.currency, source=args.source, demo=args.demo,
        cashflow=args.cashflow, fx_rate=args.fx_rate, cash_override=args.cash_override,
    )
    target = root / "data" / date_str[:7] / date_str / "nav.json"
    print(f"wrote {target} (mode={'manual' if args.total_assets is not None else 'auto'}, "
          f"unit_nav={payload['unit_nav']}, cashflow={payload['cashflow_cny']})")


if __name__ == "__main__":
    main()
