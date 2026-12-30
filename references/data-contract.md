# 数据契约

所有落盘快照必须遵守本契约。字段名是脚本与模板之间的唯一约定，改动需同步 `docs/CHANGELOG`。

## 通用必填字段

每个快照 JSON 顶层必须有：

| 字段 | 说明 |
|---|---|
| `source` | 数据来源标识，如 `demo-fixture` / `westock-mcp` / `wind-mcp` / `manual` |
| `as_of` | 数据时点，`YYYY-MM-DD` 或带时分的 ISO 8601 |
| `currency` | 该快照金额所用币种（CNY / HKD / USD…） |

财报类额外需要 `quote_as_of`：**财报数字是各报告期的历史值，行情估值是当前值**，两者时点不同，必须分别标注，禁止把盘中价当收盘价。

## 快照文件

### `data/YYYY-MM/YYYY-MM-DD/quotes.json`

```
{ source, as_of, currency, calibration_source, conflict_policy,
  price_type, price_type_by_market,
  conflicts: [ {code, field, primary_value, calibration_value, reason} ],
  quotes: {
    "<主代码>": { name, price, prev_close, chg_pct, chg_ytd, volume_ratio,
                  pe_ttm, pb, dividend_yield, high_52w, low_52w,
                  lot_size, trade_currency, status, time, price_type }
  } }
```

- `volume_ratio`（量比）用于「确认条件是否成立」的判定：跌超 3% 且量比 ≥1.5 视为放量杀跌，量比 <0.8 视为缩量。**取不到就留空或不写**，不要填 1.0——填了等于告诉下游「量能正常」，那是编出来的结论。缺该字段时页面不显示量能判断，只显示涨跌幅。
- `conflict_policy` 固定 `keep_both_and_flag`。双源分歧时**两个值都保留**在 `conflicts`，看板标「双源分歧」，禁止静默取一。
- 亏损股 PE 为负属正常，不要取绝对值。
- **`as_of` 必须写清这是哪一档快照**，三种状态不能混：收盘档（含「收盘」/`16:00`）、
  盘中档（含「盘中」，可带「非收盘价」）、盘前档（含「盘前」或「集合竞价」）。
  看板靠它决定标「收盘确认 / 待收盘确认 / 盘前参考价」。只写「今天」会让下游没法判断，
  而 `as_of` 里但凡出现「非收盘价」这类否定式，就不能再按「含收盘两字」判成收盘档。
- 盘前档额外带 `price_type`：`preopen_auction`（集合竞价参考价）或 `prev_close`
  （接口没给竞价价、只给了昨收）。后者必须再写 `status_note`，**不得把昨收当竞价价**。
- **`price_type` 是结构字段，优先级高于 `as_of` 文案**（快照级与 quote 级都可写）：
  `close`（当日收盘）、`close_backfilled`（事后回补的收盘）、`intraday`（盘中）、
  `intraday_continuous_trade`（盘前已撮合、取到连续竞价成交价）、`preopen_auction`
  （集合竞价参考价）、`mixed`（**混合档**：同一份快照里部分市场已收盘、部分仍在交易）。
- **`price_type_by_market` 只在混合档必填**，形如 `{A: close, HK: intraday}`。写成列表
  （`[A, HK]`）表示「两市场同态」，**不得**据此认定 A 股已收盘。
- **为什么不能只看 `as_of`**：15:00 档的常态就是 A 股收盘、港股仍在交易，`as_of` 只能写成
  「盘中」——只要写了「盘中」，按文案判定的审计就会把整份快照排除。结果是当天用 A 股收盘价
  换了锚，审计却拿前一交易日复算，算出十几%的假偏离并要求再次换锚，最后报「不一致 1 只」。
  文案是给人看的，结构字段才是给程序判的。
- 混合档下**只有 quote 级 `price_type=close` 的标的**可以进收盘审计与换锚判定；`intraday`
  的标的一律退回上一个收盘档取价。

### `valuation.json`

```
{ as_of, source, currency,
  percentiles_10y: { "<主代码>": { pe: {value, percentile}, pb: {...}, dividend_yield: {...} } },
  data_gap: { field, affected[], reason, policy },
  consensus: { "<主代码>": { target_price, institution_count, confidence, note } } }
```

- **缺失的分位必须是 `null` 或不出现，不能填价格分位**。
- `institution_count == 0` 的预测值必须标「平台测算值，非一手机构一致预期，需核实原文」。

### `dividends.json`

```
{ source, as_of, currency,
  coverage: { "<主代码>": "covered" | "not_covered" },
  plans: [ {code, ex_date, per_share, report_period, progress} ],
  ttm_calibration: { "<主代码>": { ttm_payout, implied_yield, note } } }
```

- 只记录**已实施**派息；不得虚构未来除权日。
- 未覆盖的市场/标的显式标 `not_covered`。
- 股息率双源分歧时，用实际派息实算并标注口径差（TTM 含中期分红 vs 仅年度方案）。

### `nav.json`

```
{ source, as_of, currency, date,
  total_assets_cny, cash_cny, position_value_cny, day_pnl_cny,
  cashflow_cny, unit_nav,
  benchmarks: { "<指数代码>": <收盘价> },
  calc_detail,            // 自动模式下记录所用汇率与收盘价快照值
  method_note, first_written_at, updated_at }
```

- 账户数值只从 `config/portfolio.yaml` 读，**不写进日志、不出现在推送正文**。
- **默认自动模式**：`record_nav.py` 不传 `--total-assets` 时直接读当日收盘确认快照 `quotes.json` 与 `portfolio.yaml` 自算市值与总资产（`shares × 收盘价 × 币种汇率 + 现金`），拒绝用盘中/盘前快照写收盘净值；现金取 `account.cash_total_cny`（缺省回退 `account.available`），可用 `--cash-override` 传当日确认现金（不改底账）。显式传 `--total-assets` 的手工模式继续兼容。
- **链式 TWR 单位净值（`unit_nav`）**：`--cashflow` 传当日净入金（入金为正、出金为负，默认 0），单位净值 = 上一单位净值 × `(总资产_t − 净入金_t) / 上日总资产`（链首 = 1.0，同日重跑幂等）。入金/出金不再扭曲收益曲线。`day_pnl_cny` 未显式指定时 = `总资产_t − 上日总资产 − 净入金_t`。
- 不足 10 个交易日不画收益曲线。

### `earnings.json`

```
{ source, as_of, currency, schema_note, quote_as_of,
  limitations: [ ... ],
  financials: {
    "<主代码>": {
      name, currency, ocf_source, conclusion_headline, periods: [
        { period, publ, type, revenue, net_profit,
          rev_yoy, np_yoy, rev_yoy_q, np_yoy_q,
          gross, net_margin, roe, eps, debt, div_ttm,
          ocf, ocf_q, ocf_yoy, ocf_q_yoy, ocf_q_base }
      ] } },
  valuation_snapshot: {...},
  peers: { "<主代码>": [ {code, name, revenue, net_profit, gross, roe, pe, pb} ] },
  announcements: { "<主代码>": [ {id, time, title, type, url} ] },
  price_reaction: { "<主代码>": { d1, d5, d20, note } } }
```

- 金额单位统一「亿元（**本币**）」。`currency` 每个标的独立字段。
- **A 股 CNY 与港股 HKD 分开存**；跨市场同业横比只比毛利率、增速、ROE、PE/PB 等**比率**，不比绝对金额。
- 报告期按自然年季度对齐；A 股 Q3 与港股 H1 的周期差必须标注。
- 近 8 季不足时按实际期数，不补零、不编造；管理层措辞/指引、分部数据若无结构化字段，标「未覆盖」。

#### 首屏结论覆盖（`conclusion_headline`）

组级可选字段，与 `periods` 平级。详情页的「一句话结论」默认由累计口径的机械判定生成，遇到
「累计难看、单季改善」这类形态会失真（典型：上半年由盈转亏但最新单季大幅减亏，机械判定只读
累计同比，会说「利润同比下滑」）。

| 规则 | 说明 |
|---|---|
| 用途 | **只覆盖首屏那一句话**，不改写 `periods` 里的任何数字 |
| 渲染 | 写了该字段 → 人工结论在上、机械判定降级为小字并标「仅作对照」；没写 → 行为与原来完全一致 |
| 禁止 | 不得用它替代数字，也不得删掉机械判定——删掉就没有可审计的基准了，等于用人工判断抹掉规则 |
| 建议 | 写清「为什么累计口径失真」（基数、口径、一次性减值等），让读者能自己判断该信哪一句 |

#### 经营现金流口径（强制）

| 字段 | 含义 | 缺失处理 |
|---|---|---|
| `ocf` | 本期**累计**经营活动现金流净额，与序列同币种 | 留 `null`，**不填 0** |
| `ocf_q` | 本期**单期** = 本期累计 − **同财年**上一披露期累计；财年首个披露期（A 股 Q1 / 港股 H1）取累计本身 | 无同年上期留 `null`，页面标「—」 |
| `ocf_yoy` | 累计同比 % | `null` |
| `ocf_q_yoy` | 单期同比 % | `null`，且不参与「偏弱」判定 |
| `ocf_q_base` | 上年同期单期值，用于判断同比分母正负 | `null` |
| `ocf_note`（每期，可选） | 该期口径备注，例如「港股 HKD 各期汇率未模拟，同比仅示意」 | 可省略 |
| `ocf_source`（组级） | 取数来源与口径说明 | 必填 |

三条硬禁止：

1. **禁止把累计当单季**。没有同年上期就留 `null`。累计值顶替单期会让「单期同比」出现无意义的天文数字。
2. **禁止跨财年相减**。4 月–次年 3 月财年（如部分中概股）与自然年 H1 不同期。
3. **港股 HKD 序列禁止跨期相减**。港股财务接口的 HKD 值是**按各期当期汇率**折算的，直接相减会把持平算成增长。港股同比一律按公告原币计算并在 `ocf_source` 标注。

含金量 = `ocf ÷ net_profit`（分子分母同币种，比率币种中性，可跨市场横比）；净利 ≤ 0 时标「不适用」，不显示负数比率。

## 可选模块快照（宏观 / 新闻）

两个模块都是**可选**的：文件不存在就不渲染对应区块，不影响首页其余部分。两者均按「含该文件的最新目录」独立读取，**不与 `quotes.json` 绑定**——宏观是周/月频、新闻是日频，跟着行情快照走会读不到。

### macro.json

```
{
  "source": "...", "as_of": "...", "currency": "mixed",
  "indicators": [
    { "key": "cn_cpi", "region": "CN", "name": "CPI 同比",
      "value": 0.4, "unit": "%",
      "period": "2025-12",            // 数据截止期
      "published": "2026-01-03",      // 数据披露日
      "indicator_name": "CPI:当期同比:月(%)",
      "status": "ok",                 // ok | uncovered
      "forecast": null, "former": null,
      "reason": null }                // status=uncovered 时必填
  ],
  "forced_refresh": {                 // 仅公布日强制重取那轮出现
    "checked_at": "2026-03-11 09:32",
    "keys": ["cn_cpi"],
    "events": ["统计局公布居民消费价格指数月度报告。"]
  },
  "calendar": {
    "next_publish": { "region": "...", "event": "...", "date": "...", "time": "...", "matched": "..." },
    "decision_events": [ { "region": "...", "date": "...", "event": "...", "kind": "decision",
                           "time": "（可选）", "remind_on": "（可选，提前提醒日，如 01-05）" } ],
    "events": [ { "region": "...", "date": "...", "time": "...", "event": "...", "kind": "data|policy_speech|other" } ]
  },
  "coverage": {
    "total_cards": 8, "with_value": 7,
    "uncovered": ["us_policy_rate"],
    "cn_us_note": "中国为当期值+同比，美国为实际/预期/前值，不可直接比较"
  }
}
```

- `period` 与 `published` **必须分开存**。「11 月看到 9 月的数」是常态，只写一个 `as_of` 会让人误以为是当期值。
- `status: uncovered` 时 `value` 置 null、`reason` 必填；**禁止用旧值或推算值填充**。
- 指标默认只在周一全量重取。若 `scripts/macro_release_due.py` 判定当天或前一天有
  白名单发布（`config/macro.yaml` 的 `release_refresh`），要**只重取命中项**并写
  `forced_refresh`，同时在 `coverage` 的说明里注明本轮是强制重取——
  不要沿用「周二至周五不重复拉指标」的旧文案，那会让读者以为这轮没取数。
- 被强制重取的那几项要加 `refreshed_at` 与 `forced_refresh_reason`；
  重取失败的项保留原值并加 `status_note`，不填 0、不推算。
- 中美口径不同（当期值+同比 vs 实际/预期/前值），`coverage.cn_us_note` 里必须写明「不可直接比较」；页面只并排看方向。
- `next_publish` 为 null 是合法状态：日历里确实可能没有白名单事件。**不允许按历史规律补一个日期**。

### news.json

```
{
  "source": "...", "as_of": "...", "window_hours": 48, "terms_version": 1,
  "items": [
    { "id": "...", "tier": "A",              // A 个股 / B 行业 / C 背景
      "title": "...", "source_media": "...",
      "publish_time": 1767579300,            // Unix 秒
      "url": "", "matched_term": "净息差", "owner": "sh601398",
      "relate_stock": [ { "code": "sh601398", "name": "..." } ] }
  ],
  "stats": { "A": 2, "B": 2, "C": 2 },
  "excluded": [ { "title": "...", "reason": "...", "would_be_tier": "A" } ]
}
```

- `tier` 只有 A / B / C。A 以 `relate_stock` 命中 `watchlist` 白名单或 `industry-topics.yaml` 中 `ah_aliases` 显式登记的同发行人 A/H 代码为判据（`ah_aliases` 只许同一发行人双向登记，不做名称模糊匹配；`peers` 纯同业代码不冒充本股，多标的拼盘稿/只挂合作方代码的归 C）；B 由本地字面匹配产生；C 是板块代码、聚合稿与语义检索补充。
- `publish_time` 统一 Unix 秒，由构建脚本按 `window_hours` 过滤并格式化，避免时区与格式歧义。**窗口 cutoff = 当前构建时间 − `window_hours`**，不锚定上次取数 `as_of`（否则取数停跑后旧闻永远落在窗口内）。快照整体超过 `window_hours` 未更新时，页面显示「行业新闻已 N 小时/天未更新」警示并把最后一批折叠留档（不放主列表、不写「本轮无命中」）；24 小时未更新但仍在窗口内时提示「新闻非最新批次」。
- `excluded` 必须保留：它既是「过滤确实生效」的证据，也是排查误杀的入口。
- 只存标题、来源、时间、链接与命中词，**不存正文**，避免版权与语境失真。

## 置信度

| 值 | 含义 | 通知要求 |
|---|---|---|
| `standard` | 有一手估值分位/财务数据支撑 | 正常 |
| `reference` | 参考级：用价格位置代理、平台测算值或数据缺口下的替代锚 | 必须附「参考级 / 低置信度、需人工确认」，不得表述为估值分位支持的买点 |

`confidence` 写在 `config/buy-bands.yaml` 每个标的条目里。数据源恢复后按 `degradation.recovery` 补数重算，从 `reference` 升回 `standard`。**例外**：`anchor_type: relative_ps`（对标市销率参考锚）是主动选择的对标锚而非取数失败降级，`confidence` 固定为 `reference`，**不因分位恢复而升级 standard，估值分位刷新必须跳过它**。

### `relative_ps` 对标市销率锚（可选，`buy-bands.yaml` 标的级字段）

```yaml
# 标的条目内：
anchor_type: relative_ps
confidence: reference
anchor: 对标可比公司市销率（一句话写清可比对象与口径）
band: [<下沿>, <上沿>]       # 由下面参数算出的每股价格（与股价同币种），审计按公式复算并比对这两项
relative_ps:
  target_arr_usd_yi: 28.5    # 目标年化收入 ARR（亿美元）
  applied_ps_lower: 8.0      # 采用市销率下界（倍）
  applied_ps_upper: 9.5      # 采用市销率上界（倍）
  usd_hkd: 7.8403            # 汇率系数（ARR 为美元、股价为港元时即 USDHKD；其他币种组合需使乘积落到股价币种）
  shares_yi: 4.87            # 总股本（亿股）
anchor_detail:
  caveat: 未审计 ARR、汇率与股本口径假设等风险说明（详情页会原样展示）
```

- 复算公式：`下沿 = ARR × applied_ps_lower × usd_hkd ÷ shares_yi`，上沿同理用 `applied_ps_upper`，四舍五入保留 2 位小数（`recalc_buy_bands.py` 对该锚按此公式核对 `band`，**不一致时 `--strict` 返回非零**）。
- **不适用方案 C 的基准价规则**：不要求 `band_base_price` / `band_base_as_of` / `low_52w_at_anchor`，不走 `(1-d)×基准价` 与 52 周低点托底，也不随现价涨跌或交易日经过自动平移/换锚。
- 若改用非美元 ARR，`usd_hkd` 字段填「从 ARR 币种折算到股价币种」的汇率即可（字段名保留仅为契约兼容，`lower_src` 报告里写作通用「汇率」）。

## 币种与代码

- 三重币种分离：`reporting_currency`（财报）、`trade_currency`（股价）、`display_currency`（账户展示）。
- 双源代码映射**只在 `config/watchlist.yaml` 维护一份**；文件名一律用主代码。
- 同业清单只在 `config/peers.yaml` 维护，标 `role: peer_only`，不进主清单、不参与价格告警、不给买入区间。

## 演示数据

`demo` 模式的快照 `source` 必须是 `demo-fixture`，并在实例 `config/instance.yaml` 里带 `mode: demo`。所有虚构数字要明显不真实（整圆数值），页面常驻「演示数据」横幅。`privacy_check.py` 会识别该标记。

## 非快照的人工配置契约

快照是「取回来的事实」，下面两份是「人写的判断」，**都不进 `data/YYYY-MM/`**——放进去会被误当成每日快照。

| 文件 | 字段契约 | 看板怎么用 |
|---|---|---|
| `config/accumulate-plans.yaml` | `plans[]`：`code` / `currency` / `lot_size` / `thesis_id` / `thesis_file` / `tiers[]`（`tier`/`price`/`shares`/`label`/`rationale`）/ `quota` / `confirmation[]` / `invalidation[]` / `odds` / `filled[]` | 分批建仓卡。缺 `code` 或 `tiers` 整条丢弃；`tiers` 某条缺 `price` 丢那一档 |
| `research/thesis-<主代码>.md` | YAML front matter：`id` / `code` / `name` / `title` / `one_liner` / `created` / `status` / `observations[]`（`id`/`name`/`check`/`due`/`status`） | 论点卡。只读 front matter，正文不内联 |

- `tiers[].price` 是**触发价**（现价 ≤ 该价即视为触及），不是目标价。
- `filled[]` 是唯一的成交记录来源；`state/dedupe.json` 的 `pushed` 只是推送去重，不得当成交。
- 两份文件缺失或解析失败都只让对应卡片消失，**不得让构建失败**。
- 完整说明见 `references/thesis-contract.md`。

