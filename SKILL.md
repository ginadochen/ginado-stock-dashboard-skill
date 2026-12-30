---
name: stock-dashboard
description: 创建并维护个人股票持仓看板：录入自选标的与持仓、生成本地 HTML 看板与个股财报详情页、可选接入中美宏观环境与细分行业新闻、把深度研究报告挂成可对账的命题清单、配置财报监控与开盘时段价格检查。当用户要求「做股票看板」「持仓看板」「盯盘面板」「财报详情页」「宏观环境面板」「行业新闻」「深度研究对账」「待验证命题」「到价提醒」时使用。不提供投资建议、不执行交易、不代为发布公网。
license: Apache-2.0
agent_created: true
allowed-tools:
disable: false
---

# Stock Dashboard

把「自选标的 + 持仓 + 财报 + 价格」组织成一套**本地、静态、可复现**的看板，并把高频判定交给可回测的脚本，而不是每次重新推理。

## 边界（先读）

- 本 skill **不提供投资建议**，所有价位、区间、分位、结论均为基于公开数据的量化参考，输出必须附 `references/disclaimer.md` 中的免责声明。
- **不执行交易**、不代下单、不改券商账户。
- **不发布公网**。看板是本地静态 HTML，默认只在生成它的电脑上看。
- 默认**不写**任何平台原生提醒、不创建定时任务、不建 git 仓库、不推送远端。这些属于写操作或对外动作，必须单独获得用户授权。
- 用户持仓、成本价、资金金额属于敏感信息：只写进实例目录的 `config/`，不进日志、不进临时目录、不进仓库、不进通知正文。

## 第 0 步：确定实例根目录

所有产物必须落在**一个用户指定的实例根目录**下（运行时由 `{{ROOT}}` 占位符替换）。该目录由用户自己指定，模板里不预置任何绝对路径。

**硬性规则**：

- skill 安装目录是**只读能力包**。禁止把任何产物写进 skill 目录、当前工作区根目录、桌面、下载目录、系统 temp 或聊天附件目录。
- 所有脚本都通过 `--root <实例目录>` 显式接收根目录；脚本**不得**用 `Path(__file__).parent.parent` 推断实例路径（那样会写到 skill 包自己里面）。
- 若用户尚未指定目录，**先问**，不要自作主张创建。
- 实例化命令：`python scripts/instance.py --root <实例目录> --mode demo|live`

## 第 1 步：录入（可跳过）

向用户展示下面这段提示，**逐字包含三条**，不得简化：

> 1. 请列出你关注的股票（名称或代码均可），以及是否已有持仓。
> 2. 如需录入持仓，请**只上传持仓表格区域的截图**，并先遮挡/裁掉账户名、资金账号、身份证号、手机号、App 顶部信息。
> 3. **截图本身仍是敏感信息**——它包含持仓金额与成本价。它只在本会话内解析，结果写入你本地 `config/portfolio.yaml`；原图不进仓库、不进日志、不随任何分发包外传。你也可以跳过，改为手工填写，或直接用演示数据。
>
> 跳过本步骤 → 自动进入 `demo` 模式，用完全虚构的数据生成看板，仅用于看样式。

规则：

- 截图是**可选**的，默认推荐手填或跳过。
- 若当前会话没有图片识别能力，自动降级为「手工填写」或 `demo`，不要卡住流程。
- 解析出的原图**不落盘**；如确需留存，只能写到实例目录 `archive/` 且必须被 `.gitignore` 排除。
- 演示标的必须与用户真实关注池无关（见 `assets/demo/`），避免从示例反推偏好。

## 第 2 步：选择模式

| 模式 | 数据 | 依赖 | 用途 |
|---|---|---|---|
| `demo`（默认） | 仓库内置**虚构**行情/财报快照 | 零 | 跳过录入时立刻看到完整样式，任何人 clone 即可运行 |
| `live` | 用户真实标的 + 现场取数 | 需行情/公告连接器 | 实际盯盘 |

- 配置文件必须显式带 `mode: demo|live`。
- `demo` 看板顶部**常驻「演示数据」横幅**，且所有数字标注为虚构。
- 切到 `live` 时**强制清空演示持仓与演示快照**并要求二次确认，绝不允许两套数据混进同一份 `config/portfolio.yaml`（否则总资产、集中度、补仓上限会悄悄算错）。
- 用户随时可从看板发起「+ 添加标的」「更新持仓」。见第 5 步。

## 第 3 步：取数（仅 live）

数据契约见 `references/data-contract.md`，踩坑清单见 `references/pitfalls.md`（**动手前必读**，那里面有十几个会静默算错的真实坑）。

- 行情与公告以**可替换适配器**方式接入（`quote` / `notice` / `finance` / `calendar` / `notify` 五个接口）。默认走 MCP；没有连接器时降级到本地 CSV/JSON，或保持 `demo`。
- 每个快照必须带 `source` / `as_of` / `currency`；双源冲突时**两个值都保留并标 conflict**，禁止静默取一。
- 取数前先跑 `python scripts/check_sources.py --root <实例目录>`；不可用源直接跳过、不重试、不阻塞，缺的数据标「未覆盖 / 参考级」。**禁止用价格分位冒充估值分位**。
- 绝不编造任何行情、财务或「一致预期」数字。没有可靠预期就写「无可靠一致预期」。
- 自动化不直接改 `config/`；`config/` 由人工或明确授权的会话「先读后写」维护。
- **可选模块取数（宏观 / 新闻）**：宏观走 `config/macro.yaml` 定义的指标路径，新闻走 `config/industry-topics.yaml` 的词表。两者都有反直觉接口行为（乱序混装表、语义检索会串），**取数前必读 `references/pitfalls.md` 的对应条目**；取不到就写 `status: uncovered` 并说明原因，不推算、不用旧值冒充当期值。

## 第 4 步：构建看板

```bash
python scripts/build_dashboard.py    --root <实例目录>
python scripts/build_stock_pages.py --root <实例目录>
python scripts/recalc_buy_bands.py   --root <实例目录>   # 区间复算与换锚审计（只读）
python scripts/record_nav.py         --root <实例目录> --date <YYYY-MM-DD> [--cashflow 0]   # 收盘净值（自动模式）
```

- 区间锚在 `band_base_price`（配 `band_base_as_of` 与 `low_52w_at_anchor`），**不是现价**；距锚定日超 20 个交易日或收盘价偏离超 10% 必须换锚，换锚只认收盘价。`recalc_buy_bands.py` 末尾的「配置与复算不一致」必须为 0，它只报数、**不写回配置**。
- **可选官方交易日历**：把 `config/trade-calendar-YYYY.json`（`{"hs": [...], "hk": [...]}` 日期数组）放进实例 `config/`，交易日数优先按官方日历日期端点计算；未覆盖区间退回本地收盘档计数并显式提示可能低估。
- **对标市销率参考锚（`relative_ps`）**：未盈利/次新标的默认 `observe_only`；仅当用户明确拍板用可比公司 ARR × P/S 反推区间时，写 `anchor_type: relative_ps`、`confidence: reference` 与 `relative_ps` 参数块（字段见 `references/data-contract.md`）。审计按独立公式复算；**估值分位定期刷新必须跳过这类标的**，不得用分位公式改写或升回 `standard`。
- **收盘净值与 TWR**：`record_nav.py` 默认自动按收盘快照 `quotes.json` + `portfolio.yaml` 自算市值与总资产（盘中快照拒绝写入），并按 `--cashflow`（当日净入金）链式计算 `unit_nav`（入金/出金不扭曲收益）；用户确认过当日入出金才传非零 `--cashflow`，确认过新现金总额可传 `--cash-override`（不改 `portfolio.yaml`）。旧的手工传参（`--total-assets --cash --position-value`）继续兼容。
- 三个计算脚本均支持 `--self-test`（无需实例即可跑纯函数自检）。

- `dashboard/index.html` 是**唯一固定入口**，覆盖更新、永不改名；企业微信收藏/浏览器书签不会失效。
- `dashboard/stocks/<主代码>.html` 是个股财报详情页，固定路径、覆盖更新。详情页会渲染「现金流与利润含金量」卡；`earnings.json` 缺 `ocf` 字段时该卡降级为「未覆盖」，**不报错、不填 0、不用净利倒推**。单期口径（累计差分、财年首期取累计、缺上期留空）见 `references/data-contract.md`。
- 所有网页**单文件自包含**（CSS/JS 内联），不引用外链资源——预览面板会剥掉 `<link>` / `<script src>`。
- 数字用等宽字体、右对齐、正收益显式带 `+`；**红涨绿跌**（中国习惯）；颜色必须配箭头或符号。
- 图表：分组柱状图 + 真实金额纵轴 + 柱端数值**常显**（悬停只作精度补充）；横轴每个报告期一个刻度，两级坐标（月份 + 年份分组带），首尾留白 ≥ 28。
- 三层信息漏斗：1 秒结论 → 2 秒结构 → 按需下钻；口径与方法收进折叠面板。
- **一次性网页要跑一次 `scripts/report_style.py`**：`reports/YYYY-MM/*.html` 这类报告是另行生成的，很容易自带一套浅色阅读皮肤，和深色看板并排像两个产品。构建完报告后执行
  ```bash
  python scripts/report_style.py "reports/YYYY-MM/*.html"
  ```
  它把看板色板、主题切换、`localStorage` 主题键注入报告，报告只保留排版结构（阅读宽度、目录、锚点），不保留自己的配色。深色下会给内联 SVG 加白色底板——图表坐标轴文字多是硬编码深色，只改 CSS 变量救不了（`var()` 在 SVG presentation attribute 里不生效）。脚本幂等，重复运行只重建注入段。

### 可选模块：宏观环境 / 行业新闻 / 深度研究对账

三个模块**默认关闭**，有数据才渲染。删掉对应文件就自动消失，不需要改代码。

| 模块 | 配置 / 源 | 状态 | 看板形态 |
|---|---|---|---|
| 宏观环境 | `config/macro.yaml` | `data/YYYY-MM/YYYY-MM-DD/macro.json` | 顶部常露倒计时条 + 折叠面板里的 6–8 张卡 |
| 行业新闻 | `config/industry-topics.yaml` | `data/YYYY-MM/YYYY-MM-DD/news.json` | A/B 类直列、C 类折叠、被过滤项可展开看理由 |
| 深度研究对账 | `reports/YYYY-MM/YYYY-MM-DD-research-<主代码>.md` | `state/research-checks.json` | 个股页顶栏按钮 + 首屏入口条 + 页内对账卡 |

- 快照按「含该文件的最新目录」独立读取，**不与 `quotes.json` 绑定**——宏观是周/月频、新闻是日频，跟着行情快照走会读不到。
- 宏观卡必须分层标注 `period`（数据期）与 `published`（披露日）；中美口径不同（当期值+同比 vs 实际/预期/前值），只并排看方向，不画同一条曲线、不算差值。
- 预期值缺失留空显示「—」，不填 0；取不到的指标标「未覆盖」并给 `reason`。
- 新闻分三层：A 个股相关（关联代码命中白名单）、B 细分行业（本地字面匹配）、C 板块背景。**只有 A 类值得推送**。
- 倒计时只认白名单数据发布。**日历里经常没有你想等的那条**，这是正常状态：此时退到 `calendar.events[]` 里真实的下一事件，并标明「非数据发布（不推算）」；若连它也没有、或声明的那条已经过期，就写「已过期…待刷新」。**任何情况下都不推算日期，也不显示负数天数**。

**深度研究对账**这块的定位要先说清：**本包不产报告，只消费报告。**

- 报告写什么、用什么工具写，由你决定；包只认格式——必须含 `## 待验证命题` 小节，四列固定（编号 / 命题 / 核对指标 / 判定条件）。契约见 `references/research-contract.md`。
- **报告不可变、状态可变**：要改判断就写新日期的新报告，绝不覆盖旧文件。否则「当时怎么判断的、后来对没对」永久无法审计，而那正是这个模块唯一值钱的地方。
- 每条命题必须挂一个**你自己财报快照里查得到的指标**，挂不上就删掉——这是把「观点」强制翻译成「待验证命题」的闸门。
- 入口显示的来源名从 `state/research-checks.json` 的 `source_label` 读，**不写死在代码里**（不同人的研究来源不同）。
- 没有报告的标的显示「未覆盖」并说明原因，不静默留空。
- 报告里**不给目标价、不给买卖点**，避免和 `config/buy-bands.yaml` 的区间体系打架。

### 可选模块：四层分工（论点 / 价格 / 执行 / 仓位）

四个问题拆成四份文件，各有一个唯一真值来源。混在一份文件里，改一个会碰坏另一个：

| 层 | 回答什么 | 文件 | 谁写 |
|---|---|---|---|
| 论点 | 为什么愿意长期持有 | `research/thesis-<主代码>.md` 的 front matter | 人工 |
| 价格 | 多贵算便宜 | `config/buy-bands.yaml` | 人工定锚 + 脚本复算 |
| 执行 | 到哪个价、买多少、什么条件下停 | `config/accumulate-plans.yaml` | 人工，脚本只读 |
| 仓位 | 最多能持有多少 | `config/portfolio.yaml` | 人工 |

- 两份新模板：`assets/templates/accumulate-plans.yaml.example`（执行计划）与 `assets/templates/thesis.md.example`（论点 front matter）。契约见 `references/thesis-contract.md`。
- 两层都**默认关闭**：没有 `accumulate-plans.yaml`、或 `plans` 为空，建仓卡整块不渲染；没有 `thesis_file` 或文件不存在，论点卡不渲染。页面其余部分照常。
- **执行参数不得写进 `buy-bands.yaml`**。那份文件被 `recalc_buy_bands.py` 审计「配置与复算是否一致」，档位价格是人工判断、公式算不出来，掺进去会让审计失真。
- **「已触及」不等于「已推送」，更不等于「已成交」**。成交只认 `filled`；`state/dedupe.json` 的 `pushed` 是推送去重记录，不是成交记录，不得用来渲染「已执行」。
- 三档合计超出本账户额度时，脚本会自己算差额并提示「须另议资金来源或账户」。**看板不自动放开额度**——自动放宽等于绕开集中度护栏。
- 论点卡只显示标题、一句话与观察点状态，**正文不内联**。`observations[].status` 只有五个合法值；非法值按「未验证」显示并保留原值，不静默丢弃。

## 第 5 步：看板发起、Agent 执行（交互 A）

静态 HTML **写不了本地文件、调不了 MCP**。因此看板上的「+ 添加标的」「更新持仓」入口是：

弹表单 → 生成一段结构化指令 + YAML 片段 → **一键复制** → 用户粘贴回 WorkBuddy 对话 → Agent 执行。

表单一律**不写** `localStorage`、不拼 URL、不进浏览器历史、不进日志；关页即丢。

Agent 收到指令后必须走完整链路，不能只加一行：

1. 备份 `config/`，**先读后写**更新 `watchlist.yaml`（双源代码映射）
2. 为该标的配同业（`peers.yaml`），或显式标 `watch_only`
3. 取近 8 季财报与公告 → 落 `data/YYYY-MM/YYYY-MM-DD/earnings.json`
4. 生成买入区间基准库条目（`buy-bands.yaml`），或标 `observe_only`
5. 生成 `dashboard/stocks/<主代码>.html`
6. 首页三处加入口（观察池表 / 价格轴 / 持仓卡）
7. 重建首页、更新 `state/`、跑 `layout_check.py`

「更新持仓」同理要联动总资产、集中度红线、补仓上限与净值基准。

## 第 6 步：自动化（需单独授权）

定时任务**不属于 skill**，只能由 Agent 在用户授权后创建。模板见 `references/automation-prompts.md`，调度规则见 `references/scheduling.md`。

关键点：只在开盘时段跑、单时点规则、A/H 两套交易日历、无触发不推送、同一档位只推一次、收盘日汇总。禁止全天轮询。

启用了宏观 / 新闻模块时，**不新增任务**：宏观挂 09:30 那条（周一全量、其余日只查日历，但 `scripts/macro_release_due.py` 判定当天或前一天有发布时只重取命中项），新闻挂 `config/alert-rules.yaml` 的 `news_hours`（默认 10:00 / 14:00）那两条整点。没启用就把对应步骤整段删掉，不留空步骤。

用户嫌最早的盘中任务太迟时，可选加一条盘前集合竞价检查（模板 C，`config/alert-rules.yaml` 的 `preopen_hour`）。**它是额外任务，须先确认**；竞价阶段取到的是参考价不是成交价，去重要用独立字段，不能占用当天档位确认的名额。

## 第 7 步：自检

```bash
python scripts/privacy_check.py --root <skill 目录> --strict   # 仓库隐私扫描，必须 0 命中
python scripts/layout_check.py  --root <实例目录>     # 产物是否越界、临时文件是否清理
python scripts/build_dashboard.py    --root <实例目录> --self-test
python scripts/recalc_buy_bands.py   --root <实例目录> --strict   # 不一致或缺字段 → 退出码 1
```

`demo` 模式必须能在**零连接器、零网络**下从 clone 到生成成品全程跑通。

## 参考文件（按需加载）

| 文件 | 何时读 |
|---|---|
| `references/pitfalls.md` | 动手取数或改脚本前，**最高价值** |
| `references/research-contract.md` | 写深度研究报告、配置对账状态、想接入外部研究来源时 |
| `references/thesis-contract.md` | 写投资论点、配置分批建仓计划、调四层分工边界时 |
| `references/data-contract.md` | 定义快照字段、币种、置信度时 |
| `references/methodology.md` | 计算买入区间、集中度护栏时 |
| `references/scheduling.md` | 配置定时任务时 |
| `references/automation-prompts.md` | 生成自动化 prompt 时 |
| `references/disclaimer.md` | 任何含价位/仓位/结论的输出 |
| `references/remote-access.md` | 用户提出「想在手机上/公网上看」时，先读代价与边界 |
| `docs/PRIVACY-AUDIT.md` | 发布前隐私验收 |
