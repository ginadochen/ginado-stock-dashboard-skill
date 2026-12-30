# Changelog

All notable changes to this project are documented here. Dates use `YYYY-MM-DD`.

## [0.9.0] - 2026-12-30

从私有生产实例（12-15 至 12-30 的迭代）反哺**通用**能力。严格保持本包边界：本地静态 HTML、不发布公网、零第三方依赖可跑 demo、`--root` 显式传参、不含任何真实持仓与账户数据。所有新增逻辑均补 `--self-test` 单元断言。

### 修复

- **新闻窗口按当前时间滚动，不再锚定上次取数 `as_of`**（`scripts/build_dashboard.py` `render_news`）：旧实现 `cutoff = as_of − window_hours`，取数任务停跑后旧闻永远落在窗口内冒充新新闻，空列表还写「本轮无命中」。现改为 `cutoff = now_ts − window_hours`（`now_ts` 可注入参数便于确定性测试）；新增 `_parse_asof_ts` 兼容 `YYYY-MM-DD HH:MM` 与 ISO8601；快照年龄 ≥ 窗口时显示「行业新闻已 N 小时/天未更新」警示与「这不是近期无新闻」说明，最后一批新闻折叠在 `<details>` 留档（不平铺、不写「本轮无命中」）；24h 未更新但未超窗口时提示「新闻非最新批次」。`demo` 模式参照时点取快照自身 `as_of`（与 `render_env_bar` 的 `show_age` 约定一致），避免固定日期 fixture 在真实时钟下被判超期而隐藏 A/B/C 与 `excluded` 演示分支。
- **休市档确认标记不写「今日」**（`confirm_flag`）：quote 的 `as_of` 含「休市」时，涨跌幅标签改用 `MM-DD 收盘`，避免休市沿用上一交易日收盘价被读成当天行情。
- **跨年交易日覆盖按日期端点判定**（`scripts/recalc_buy_bands.py`）：新增 `load_trade_calendar(root)` 与 `count_trade_days(closes, since, calendar, market, until)`（返回 `(days, source)`），支持 `config/trade-calendar-*.json`（`hs` / `hk` 数组，多年度合并取并集）。只有 `[min(days), max(days)]` 完整覆盖 `[since, until]` 才按官方日历计数，否则退回本地收盘档并在审计报告显式提示「可能低估」。

### 新增

- **`relative_ps` 对标市销率参考锚**（用于未盈利 / 上市不足一年、PE 与历史分位失真，且人工拍板用可比公司 ARR × P/S 反推的场景）：
  - `recalc_buy_bands.py`：新增 `compute_relative_ps(entry)`，公式 `ARR × P/S × 汇率 ÷ 总股本`；`audit()` 对该类型单独复算并比对配置 `band`（`--strict` 下不一致退出码 1），不要求 `band_base_price` / 52 周低点托底、不走 `(1-d)` 分位公式、不触发换锚；`render()` 单独打印对标行。自检覆盖公式、股本 ≤ 0 拒绝。
  - `build_dashboard.py`：观察池对 `anchor_type == "relative_ps"` 显示 `参考级 · 对标P/S` 徽标。
  - `build_stock_pages.py`：区间卡下方渲染对标市销率参数块（ARR、P/S 区间、汇率、股本）、「不随股价平移、不应被估值分位刷新覆盖」提示与 `anchor_detail.caveat`。
- **`record_nav.py` 重写：自动收盘自算 + 链式 TWR 单位净值**（零 PyYAML 强依赖，走 `common.load_yaml` / `load_json`）：
  - 不传 `--total-assets` 时自动模式：读 `data/YYYY-MM/<date>/quotes.json`（校验收盘确认，盘中/盘前/集合竞价拒绝写入且不生成文件）与 `config/portfolio.yaml`（`holdings[].code/shares/trade_currency`），按 `shares × 收盘价 × 币种汇率 + 现金` 算市值与总资产（港币汇率优先级 `--fx-rate` > 快照 `fx_hkdcny` > `fx.rate`；人民币持仓汇率恒 1；现金优先级 `--cash-override` > `account.cash_total_cny` > `account.available`）。
  - 链式 TWR `unit_nav` 与 `--cashflow`（净入金，入金正出金负）：`u_t = u_{t-1} × (总资产_t − 净入金_t) / 上日总资产`（链首 1.0，同日重跑幂等）；`day_pnl_cny` 未显式传时 = `总资产_t − 上日总资产 − 净入金_t`。手工模式继续兼容，`--self-test` 支持免 `--root` 运行。
- **配置模板与契约文档**：`buy-bands.yaml.example` 增加交易日历与 `relative_ps` 字段说明；`industry-topics.yaml.example` 增加可选 `ah_aliases`（同发行人 A/H 双向代码显式映射）并明确 A 类判据收紧为 watchlist 或 `ah_aliases`（peers 纯同业不冒充本股）；`data-contract.md`（`nav.json` 新字段与 TWR、`ah_aliases`、新闻滚动 cutoff、`relative_ps` 契约）、`methodology.md`（未盈利/次新选锚条件）、`pitfalls.md`（第 49–51 条：新闻 cutoff 锚定旧 `as_of`、跨年日历年份集合误判、参考锚被分位刷新冲掉）、`automation-prompts.md`（收盘净值调用示例）与 `SKILL.md` 同步。

### 生产端改动中明确**未**搬进本包的

- **Cloudflare Workers 托管、公网发布脚本与 PIN 门**（`publish_cloudflare.py` 等）：绑定个人 CF 账号与域名，且违反本 skill「不发布公网」的核心边界。
- **真实持仓、现金、个人标的的区间与对标测算备忘、`docs/` 方案文档**：含私人财务信息，绝不进开源包（本包实例数据全部来自虚构 `assets/demo/`）。
- **生产端新增的几个直接改写 `config/` 的自动化脚本**（`apply_valuation_refresh.py`、`rebase_denominator.py` 等）：与本包「自动化不直接改 `config/`，配置由人工或明确授权会话先读后写」的约束冲突；只把其中无副作用的公式复算/审计规则提炼进只读脚本。2027 年的具体交易日日期数据也未预置（机制支持用户自放 `trade-calendar-YYYY.json`）。

### 验证

- `build_dashboard.py --self-test`、`recalc_buy_bands.py --self-test`、`record_nav.py --self-test` 全部通过（新增滚动新闻窗口/休市标签/跨年日历端点/`relative_ps` 复算/TWR 出入金中性等断言）。
- 离线 demo 全流程（`instance.py` → `build_dashboard.py` → `build_stock_pages.py` → `recalc_buy_bands.py` → `layout_check.py` → `privacy_check.py`）通过；`example/dashboard/` 已用最新 demo 重建。
- 另在临时目录实测：带 `relative_ps` 标的的实例 `recalc_buy_bands.py --strict` 复算一致通过；`record_nav.py` 对 demo 持仓自动模式写入成功且同日重跑幂等。
- `privacy_check.py --root . --strict`（另附私有真实自选代码组合参数扫描）0 命中；模板/文档硬编码扫描、脚本路径推断扫描、内联 JS `node --check`、`compileall` 全部通过。

## [0.8.2] - 2026-12-15

### 修复

- `scripts/layout_check.py`：`ALLOWED_TOP` 顶层白名单补 `docs`。此前把本脚本用于带 `docs/`（方案文档、CHANGELOG）的实例目录时，会把 `docs` 误报为 `unexpected top-level entry`，只能跳过布局检查或手工删目录。

### 验证

- `layout_check.py --root .sandbox/demo` 通过；`build_dashboard.py --self-test` 与 `recalc_buy_bands.py --root .sandbox/demo --self-test` 通过。

## [0.8.1] - 2026-12-15

补一处展示缺口：宏观环境条此前没消费 `calendar.decision_events`。日历里明明有 FOMC 这类利率决议，页面上除「下一个数据」倒计时外看不到「提前 1 天提醒」这条约束。同步生产端 2026-12-04 的修复。

### 新增

- **环境条「决策事件」chip**（`decision_chip()`）。取未来 ≤10 天内最近的 `calendar.decision_events`（按日期+时间排序），渲染 `决策事件 <日期> <事件>（N 天后[ · <remind_on> 提醒]）`；与 `next_publish` 是同一条时不重复挂，有 `remind_on` 时改挂 `提醒：<日>（提前 1 天）`；已过期或 >10 天不挂。参照日与环境条一致（demo 模式取快照日），因此演示 fixture 里 2026-01-06 的 FOMC 演示事件稳定显示「1 天后」而不是「已过期」。
- `references/data-contract.md`：`decision_events[]` 增可选字段 `time`、`remind_on`。
- `example/dashboard/index.html` 由 demo 实例重建（新增决策事件 chip；其余差异仅构建时间）。

### 说明（生产端另两处 12 月修复未搬）

- 「已在区间内」确认措辞（生产 12-03）：包内 `band_state()` 自 v0.7.0 起就是按快照时段分支的独立实现（盘前 / 收盘 / 盘中三态 + 放量杀跌待确认），不存在固定句缺陷，无需改动。
- Wind `not_used` 三态表述（生产 12-14）：包内 `source-health.json` 契约只有 `sources.calibration.status`（unknown / down / unavailable 等），没有 `effective_status=not_used` 这一态，不适用。

### 验证

- `build_dashboard.py --self-test` 通过（新增 6 条 `decision_chip` 断言）。
- `build_dashboard.py --root .sandbox/demo` 重建成功，输出含「决策事件 2026-01-06 FOMC 议息会议（演示）（1 天后）」。
- `recalc_buy_bands.py --root .sandbox/demo --self-test` OK；`privacy_check.py --root . --strict` 0 命中；`layout_check.py --root .sandbox/demo` OK。
- 截图未重截（`docs/screenshots/01-home.png` 的环境条尚未含新 chip）。

## [0.8.0] - 2026-11-30

这一版**不加新卡片、不改首页结构**，只修「审计和文案说了不真实的话」。三条都属正确性缺陷，与功能扩展不是一个量级，混在一起会让回归范围失控。

### 新增

- **复算审计识别混合档快照**（`is_mixed_close_snapshot()` / `quote_is_close()`）。A 股 15:00 收盘、港股 16:00 才收，所以 15:00 档的常态是「A 股已收盘、港股仍在交易」，这类快照的 `as_of` 只能写「盘中」。原来按「含收盘二字且不含盘中」判定，会把整份快照排除——后果不是报错，是**审计说谎**：当天用 A 股收盘价换了锚，审计却拿前一交易日复算，算出十几%的假偏离、再要求换一次锚，最后报「配置与复算不一致 1 只」，查到这一步的人会去怀疑配置。判据改看结构字段（`price_type=mixed` + `price_type_by_market.A == close` + quote 级 `price_type`），文案是给人看的、会随档位改写。
- **详情页「一句话结论」支持人工覆盖**（`financials.<code>.conclusion_headline`）。累计口径的机械判定会把「上半年由盈转亏、但最新单季大幅减亏」读成「利润同比下滑，需关注盈利质量」。现在可以写一句话覆盖首屏，**机械判定不删除**、降级为小字并标「仅作对照」——删掉就没有可审计的基准了，等于用人工判断抹掉规则。

### 变更

- `quotes.json` 新增可选字段 `price_type`（`close` / `close_backfilled` / `intraday` / `intraday_continuous_trade` / `preopen_auction` / `mixed`）与 `price_type_by_market`（仅混合档必填）。**结构字段优先级高于 `as_of` 文案**。
- `financials.<code>` 新增可选 `conclusion_headline`，只覆盖首屏那一句，不改写 `periods` 里的任何数字。
- 持仓卡新增口径说明：成本口径为**持仓成本**（非摊薄成本），市值按折算率 × **收盘价 / 盘中价 / 盘前参考价**重算。三个词按快照状态派生——写死任何一个，都会让同一张卡一边标「已收盘」一边说「按盘中价重算」。与券商金额的差异按条件句式提示，不断言差异必然存在。
- 演示实例新增一份混合档快照（`data/2025-12/2025-12-31/`），日期刻意早于主快照，只验证「审计能看见」，不把演示成品变成盘中态。
- `docs/screenshots/` 改为 1400 宽视口 1x 直出。此前是 2x 采样再降采样，十张合计约 2.5 MB；现在约 790 KB。清晰度实测可读，代价是 Retina 屏上略软。

### 修复

- **混合档被整份排除导致审计误报**。同一份配置下，旧逻辑取前一交易日的价、算出 +12.73% 的假偏离并判定「需换锚」；新逻辑取当天 A 股收盘价，偏离 0%、判定不换锚。
- **演示数据自相矛盾**：某标的上年净利 100 亿、本年 −27 亿，`np_yoy` 却填 −0.8（几乎持平）。从盈利 100 亿到亏损 27 亿不可能叫持平，已改为真实同比 −126.34%，并配上 `conclusion_headline` 作为「累计口径失真」的演示案例。
- **`instance.py --force` 在 demo 模式下不清空 `data/`**。改了演示快照的日期后，旧目录会残留，审计同时读到新旧两份快照，结论取决于残留而不是配置——这类「看起来随机」的差异排查成本极高。现在 demo 模式先清 `data/` 再重建，保证幂等。
- 形态漂移防护：`price_type_by_market` 存在 `{A: close}` 与 `[A, HK]` 两种写法，后者表示「两市场同态」，**不能**当成 A 股已收盘去 `.get("A")`，否则直接抛异常。已加类型判断与自检断言。

## [0.7.0] - 2026-11-25

这一版把「为什么买 / 到哪买多少 / 最多能买多少」从一句口号拆成可核对的结构，并补上「到价不等于买点」的判定——之前它只是模板里的一句形容词。

### 新增

- **四层分工**：论点（`research/thesis-<代码>.md` front matter）／价格（`config/buy-bands.yaml`）／执行（`config/accumulate-plans.yaml`）／仓位（`config/portfolio.yaml`），各有唯一真值来源。契约见新增的 `references/thesis-contract.md`。
- **分批建仓计划卡**：三档并排，显示触发价、本档股数、距现价、赔率与依据。赔率带两条护栏——下行参照高于买点时直接说明（不输出负比率），分母 <5% 时显示 `>10 : 1`（否则会算出 30:1 这类失真值）。**额度冲突由脚本派生**：三档合计超出本账户额度时自动算出差额并提示「须另议资金来源或账户」，不依赖人工在配置里手写。
- **投资论点卡**：一句话论点 + 观察点状态灯 + 正文路径，**正文不内联**（看板是状态面板，不是阅读器）。非法 `status` 按「未验证」显示并保留原值，不静默丢弃。
- **确认判定 `confirm_flag()` / `below_lower_note()`**：跌超 3% 且量比 ≥1.5 视为放量杀跌，量比 <0.8 视为缩量，字段缺失返回空串（不猜、也不用沉默暗示已确认）。价格轴新增状态行，四态互斥：在区间内·收盘确认 / 在区间内·放量杀跌待确认 / 盘前参考价不可判定 / 零成交不可判定 / 跌破下沿。
- **环境条「下一事件」回退**：声明的 `next_publish` 已过期时，从 `calendar.events[]` 排序后取最近一条未过期事件，并标明它是「数据发布」还是「议息/会议（非数据发布，不推算）」；两者都没有时写「已过期…待刷新」，与「未覆盖」区分开——两种情况的指引完全不同。
- 新增两个模板：`assets/templates/accumulate-plans.yaml.example`、`assets/templates/thesis.md.example`。

### 变更

- `quotes.json` 新增 `volume_ratio` 可选字段；**取不到就留空，不要填 1.0**（填了等于替数据下结论）。
- 环境条倒计时的参照日改为 `max(as_of, 今天)`（demo 模式仍用快照日，因为 fixture 定在过去）。快照隔日再打开页面时，昨天的事件不会再被算成「1 天后」。
- 价格轴两端的刻度标签不再居中偏移，之前有一半被裁到卡片外。
- `layout_check.py` 的顶层白名单加入 `research/`。
- `docs/screenshots/` 扩到十张，新增分批建仓卡与论点卡。

### 修复

- **内置零依赖 YAML 解析器不支持 flow 序列**。`band: [5.53, 6.01]` 这类写法会被当成字符串，于是 `parse_band` 拿不到列表、整段买入区间退回「— 另算」——**没装 PyYAML 时看板看起来像没数据**。同时 `alert-rules.yaml` 里的多行普通标量（直接换行续写）会让解析器抛 `unexpected indent`，整个构建失败。两处都修了：`_scalar` 支持 `[a, b]` / `{k: v}`，多行文本在模板里改成 `|-` 块标量；`load_yaml` 的解析失败信息现在会带上文件名与修法，不再只抛裸 `ValueError`。
- **「当日量比显著放大」曾被写死成常量**。某天标的实为 0.00%、量比 0.93（缩量），页面仍显示「放量杀跌」，与同页按数据算出的标记自相矛盾。现在尾句一律由当日量能派生。
- 演示数据原本拿现价当锚（`band_base_price` = 当日 `price`），而 `上沿 = 基准价×(1−d)` 且 `d ≥ 3%`，导致**现价必然高于上沿、所有标的永远进不了区间**，与「在区间内」相关的分支一条都不会渲染。改为把一只演示标的锚在更早一天的高位（偏离 −7.5%，不触发换锚）。

### 不适用（本包数据契约不含以下字段，故无对应修复）

- `source_health` 双源降级口径、`report_file` 为 null 的渲染、双源分歧空数组提示、按现价重算股息率列：这四项在生产实例里有对应问题，但本包快照契约中没有这些字段。硬加保护等于给不存在的变量写分支。

## [0.6.0] - 2026-11-25

这一版补上三处「规则说了、代码没做」的缺口：买入区间的锚会漂、集中度分母虚设、利润有没有变成现金看不出来。

### 新增

- **买入区间换锚与审计（`scripts/recalc_buy_bands.py`）**。区间不再按现价算，锚是 `band_base_price`（配 `band_base_as_of`），并单独留档锚定日的 52 周低点 `low_52w_at_anchor`。两条换锚触发：距锚定日超 `base_max_trade_days`（默认 20）个交易日，或最新**收盘价**相对基准价偏离超 `base_max_drift`（默认 10%）；盘中价一律不触发。下沿在「52 周低点高于上沿」时退回 `上沿×0.92`，防止区间倒挂。脚本只读，末尾「配置与复算不一致」必须为 0，支持 `--json` / `--strict` / `--self-test`。
- **集中度方案 B**：分母改为**当前总资产**，只在入金/出金达 5% 或每月首个交易日重置，刻意不因股价下跌下调。逐票上限放 `caps`，上限金额 / 剩余空间 / 可补股数全部由脚本派生，配置里不再写死金额。新增 `exemptions`（临时豁免）：只覆盖上限、必须带 `expires_at`，到期自动回落并在页面标出剩余天数。
- **经营现金流质量模块**。`earnings.json` 每期新增 `ocf` / `ocf_q` / `ocf_yoy` / `ocf_q_yoy` / `ocf_q_base`，组级 `ocf_source`。详情页新增「现金流与利润含金量」卡：5 格数字 + 单期柱状图（缺同年上期的期次标「—」留白）+ 五档判定（警示 / 健康 / 偏弱 / 中性 / 不适用）。看板观察池新增「现金含量」列，持仓卡新增经营现金流格。
- `references/methodology.md` 新增「现金流质量」与改写后的「可接受价格带」「集中度护栏」；`references/data-contract.md` 新增经营现金流口径与三条硬禁止；`references/pitfalls.md` 新增第 43、44 条（累计当单季、港股 HKD 跨期相减）。

### 变更

- `assets/templates/buy-bands.yaml.example` 的 `method` 由扁平字符串改为嵌套结构（含 `base_price_rule`）。旧实例的扁平写法仍能读，页面会提示「尚未配置换锚阈值」。
- `assets/templates/portfolio.yaml.example` 的 `concentration_limit` 重写为方案 B；`max_add_shares` 从配置移除，改由脚本按「分母 × 上限 × 整手」派生。
- 现金流判定与文案由构建脚本逐期生成、随 payload 下发，页面 JS 只在切换报告期时替换文本，**不重复实现规则**。
- `docs/screenshots/` 八张图全部按 demo 实例重截（深色，1400 宽，2× 采样后缩小）。

### 修复

- 详情页不再声称「经营现金流无结构化字段」——字段有了，声明还留着会让页面自相矛盾。
- 持仓市值对**展示币种**的持仓重复乘了一次汇率（本币持仓会被多乘 0.85）。
- demo 财报的 `type` 标签与报告期不符：3 月底也标 `FY`，改为按月份输出 `Q1累计 / H1累计 / Q3累计 / FY`。不改的话「累计 − 累计 = 单季」会把单季差分算错。
- 「可接受价格带」面板在 `method` 变成映射后会把 Python dict 字面量打印到页面上。

## [0.5.0] - 2026-11-13

一次性报告不再自带一套皮肤。看板和研报现在共用同一套色板与主题状态。

### 新增

- **`scripts/report_style.py`**：给 `reports/` 下的一次性网页注入看板视觉系统。做法不是替换报告模板，而是在原文档上叠一层：把报告页常见的两套变量名（`--paper/--ink/--secondary/--line/--brand` 与 `--bg/--panel/--text/--border/--accent`）都映射到看板色板，修正卡片、按钮、目录浮层里硬编码的浅色底，插入与看板相同的主题按钮并共用 `stock-dashboard-theme` 这个 localStorage 键，深色下给内联 SVG 加白色底板。幂等，重复运行只重建注入段；`--dry-run` 可先看会改哪些文件。
- **`references/remote-access.md`**：用户提出「想在手机上/公网上看」时的边界文档。讲三种形态的取舍（本机文件 / 隧道回源 / 上传托管）、门禁为什么要放两层、报告目录要单独挂载、进程必须常驻，以及一张按状态码定位的排查表。**只给思路不给脚本**——这一步和用户自己的域名、账号强绑定，照抄别人配置大概率卡在「为什么我没有这个选项」。

### 变更

- `SKILL.md` 第 4 步补「一次性网页要跑一次 `report_style.py`」，参考文件表加入 `remote-access.md`。
- `SKILL.md` 的 description 由「不发布公网」改为「不代为发布公网」——文档可以讲怎么做，但 skill 本身不代为部署。
- `references/pitfalls.md` 新增「一次性网页」一节（第 41、42 条）：报告自带皮肤的代价与两套变量名的坑；SVG 的 `fill`/`stroke` 是 presentation attribute，`var()` 在其中不生效，只改 CSS 变量救不了图表。

## [0.4.0] - 2026-11-13

把「我当时的判断」变成可对账的资产。这是第三个可选模块，与宏观、新闻同级。

### 新增

- **可选模块：深度研究对账**。`reports/YYYY-MM/YYYY-MM-DD-research-<主代码>.md` 出现的标的，
  详情页长出顶栏入口按钮、首屏入口条、页内「研究结论对账」卡片三处；没有报告的标的显示「未覆盖」
  并说明原因。删掉报告文件，整块自动消失，不需要改代码。
- `references/research-contract.md`：报告格式契约（`## 待验证命题` 四列表格是解析契约）、
  状态文件语义、调研来源的实测质量对比（哪个话题类型找得到东西、哪个找不到）。
- `state/research-checks.json`：命题核对状态，由 `instance.py` 初始化。
  **只存状态不存正文**，正文永远从报告 Markdown 现读，避免两份真相。
- `scripts/build_stock_pages.py` 新增 `latest_research` / `parse_props` / `load_checks` /
  `research_card` / `research_strip`。缺报告、缺小节都返回空而不抛错——一份格式错误的报告
  不能炸掉全部详情页。
- `assets/demo/research/`：一份完全虚构的示例报告 + 对应状态，`--mode demo` 时自动落到
  `reports/`，让新用户 clone 下来就能看到这个模块长什么样。
- `docs/screenshots/07-research-entry.png`、`08-research-card.png`。
- `references/pitfalls.md` 新增 36–39：报告不可变、状态文件不存正文、未覆盖不许静默留空、
  内容入口不要复用导航按钮的样式类。

### 变更

- **`example/` 改成镜像「实例根」结构**：`example/dashboard/` + `example/reports/`，
  原来平铺的 `example/index.html`、`example/stocks/` 已删除。理由：研究报告在 `<实例根>/reports/`，
  详情页链接是 `../../reports/…`，平铺结构下这个链接会跑到仓库外面，点不通。
- README 的「先看效果」入口改为 `example/dashboard/index.html`。

### 修复

- 首页「分红日历」与「收益曲线」改为常驻展开，不再折叠。折叠面板对两块常看的内容没有意义，
  反而多一次点击。
- **状态文件写坏会让 6 个页面全部构建失败**。`state/research-checks.json` 是手工编辑的，
  一个尾逗号就抛 `JSONDecodeError`，整个看板出不来。现在降级为「全部待观察」并在 stderr
  报警，既不炸页面也不掩盖。报告 Markdown 存成 GBK 编码时同理，降级为「命题缺失」。
  这条是边界自测时打出来的，happy path 上永远看不到。

### 设计取舍

- **只开源「对账」，不开源「怎么产报告」**。产报告要接外部检索服务、要账号凭证，
  陌生 clone 下来第一步就卡死；把一个装好也用不了的东西写进包里，等于给用户一个假承诺。
  这个包负责把研究变成可对账的资产，不负责替你写研究。
- **入口显示的来源名从 `source_label` 读，不写死在代码里**。不同人的研究来源不同，
  在 UI 里硬编码一个供应商名字，等于替所有用户声明了来源。
- **对账卡不放进首屏**。详情页主线是「结论 → 数据验证 → 预期差」，研究是另一条线，
  硬插中间会切碎数据流；用首屏入口条解决可见性，比移动整卡划算。

## [0.3.0] - 2026-11-13

修三个「数据看起来是新的、其实不是」的问题。都不影响首次安装，但长期运行后会咬人。

### 新增

- `scripts/macro_release_due.py`：判断今天或昨天有没有白名单内的宏观发布，输出该重取哪几项。
  只读本地文件、不调 MCP，判定失败返回空而不是抛错。
- `config/macro.yaml` 模板新增 `release_refresh`（关键词表、`window_days`、讲话/纪要排除词）
- `references/automation-prompts.md` 新增模板 C「盘前集合竞价检查」，并给模板 A 加公布日重取判定
- `config/alert-rules.yaml` 模板新增 `preopen_hour` 占位符

### 修复

- **宏观滞后最多 5 个交易日**：原来「周二至周五只查日历」没有配套的重取机制，周三公布的 CPI
  要等到下周一才进看板。现在自动化每天跑一次判定脚本，命中就只重取受影响指标并写 `forced_refresh`。
- **快照过期不报警**：看板按「含该文件的最新目录」读快照，某天任务挂了不会报错，只是继续显示上一天的数据。
  现在环境条带 `data-asof`，由内联 JS 按**打开页面的时间**算「N 小时前更新 / 已 N 天未更新」，
  新闻超 24h、宏观日历超 48h 标橙。演示模式不显示该标记（虚构数据日期是固定的，会永远显示过期）。
- **「已收盘」是写死的**：状态标签原来固定输出 `已收盘 · as_of`，盘中打开也在说收盘。
  现在分三态：收盘 / 盘中 / 盘前参考价。**判收盘档不能只查「收盘」两字**——盘中快照的
  `as_of` 常写「非收盘价」，会被误判成收盘档，把没确认的价说成已确认。
- 新闻取数全部失败时，不再用空列表覆盖当天快照（否则看板显示「刚更新、0 条」，掩盖了失败）。

### 文档

- `references/pitfalls.md` 新增 34–35：子串判断把盘中当收盘、盘前竞价价不是成交价且去重要独立字段
- `references/data-contract.md`：`quotes.json` 的 `as_of` 三态与 `price_type`、`macro.json` 的 `forced_refresh`

## [0.2.0] - 2026-11-12

新增两个**可选**模块：宏观环境与行业新闻。两者默认关闭，有快照才渲染，删掉快照即消失。

### 新增

- `config/macro.yaml` 模板 + `assets/demo/macro.json`：中美 6–8 项指标定义、取数路径、未来日历白名单、提醒规则
- `config/industry-topics.yaml` 模板 + `assets/demo/news.json`：细分行业词表、A/B/C 分层、过滤与合规规则
- 首页新增顶部常露的「环境条」（下一个数据倒计时 + 覆盖概览）与可折叠的宏观指标面板
- 首页新增行业新闻列表：A/B 类直列、C 类折叠、被过滤项可展开看理由
- `references/pitfalls.md` 新增 5 条（29–33）：语义检索不是字面匹配、宏观接口 `start/end` 陷阱、乱序混装表、一篮子字段的行类型、日历无指标代码
- `references/data-contract.md` 新增 `macro.json` 与 `news.json` 两个 schema

### 变更

- 分红日历与收益曲线改为默认折叠，给新模块腾出首屏空间
- `build_dashboard.py` 的宏观/新闻快照按「含该文件的最新目录」独立读取，不与 `quotes.json` 绑定
- `example/index.html` 重建，包含两个新模块的演示形态
- 仓库更名为 `ginado-stock-dashboard-skill`（GitHub 对旧地址保留重定向，已 clone 的本地副本只需 `git remote set-url`）
- README 重写：按六项主要功能逐条展开，新增「需要添加的连接器」一节（腾讯自选股主源 / Wind 校准源 / 企业微信推送通道），删掉原有的问题对照表与冗长清单
- README 增加「界面」一节，6 张截图放在 `docs/screenshots/`，全部取自 demo 实例（虚构数据）。`privacy_check.py` 与 `.gitignore` 相应放行该目录，其他任何路径的图片仍然判 FAIL，规则见 `docs/screenshots.md`
- **补齐宏观与新闻的定时任务模板**：`references/automation-prompts.md` 之前只有「财报监控」和「盘中价格检查」两个模板，装着 skill 的人建了任务也不会去取宏观和新闻，两块永远空着。现在模板 A（09:30）加了宏观取数与日历提醒（第 14–16 步），模板 B（盘中）加了行业新闻取数（第 9 步，仅 `news_hours` 那两条整点执行）。不新增任务、不改调度节奏；没启用可选模块时要求整段删掉而不是留空步骤。`alert-rules.yaml.example` 相应新增 `news_hours` 字段，`instance.py` 补对应占位符默认值

## [0.1.0] - 2026-11-11

首次公开发布（初始能力包）。

### 新增

- `SKILL.md`：8 步工作流、截图录入的三层隐私提示、demo/live 物理隔离、交互 A（看板发起 → Agent 执行）、授权纪律
- `references/`：28 条实测踩坑清单、数据契约、方法论、调度规则、自动化 prompt 模板、免责声明
- `scripts/`：7 个参数化脚本，全部以 `--root` 显式接收实例目录，不推断 `__file__` 路径
  - `instance.py` 从模板实例化 demo/live 实例（模板占位符用 `string.Template`）
  - `build_dashboard.py` / `build_stock_pages.py` 输出单文件自包含 HTML
  - `check_sources.py` 数据源健康自检与自动降级
  - `record_nav.py` 每日净值埋点
  - `privacy_check.py` 仓库隐私扫描（默认拒绝式白名单）
  - `layout_check.py` 产物目录合规检查
- `assets/templates/`：`agent.md` 模板 + 5 份 `*.yaml.example`，全部用 `{{占位符}}`，不含任何具体金额、姓名、路径
- `assets/demo/`：完全虚构的演示行情与财报快照（`source: demo-fixture`）
- `example/`：demo-offline 生成的成品看板（首页 + 个股财报详情页）
- 看板交互：「+ 添加标的」「更新持仓」生成可复制指令，表单数据不写 `localStorage`、不拼 URL
- Apache-2.0 许可证、NOTICE、PRIVACY、SECURITY、隐私验收文档、CI 工作流

### 设计决策

- **开源的是能力，不是实例**：仓库只提交能力包与虚构演示，真实实例由用户在本机创建
- **默认拒绝式 `.gitignore`**：`*` + `!` 白名单，新增文件默认不进仓库
- **demo-offline 为默认**：零连接器、零网络即可从 clone 跑到成品
- **不打包任何供应商数据**：live 模式的数据合规义务由使用者承担
- **脚本不直连 MCP**：取数由 Agent 完成并落盘，脚本只读本地快照，便于复现与回测
