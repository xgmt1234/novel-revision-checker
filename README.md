# novel-revision-checker

[![CI](https://github.com/xgmt1234/novel-revision-checker/actions/workflows/ci.yml/badge.svg)](https://github.com/xgmt1234/novel-revision-checker/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-green.svg)](https://www.python.org/)

[**在线试用（GitHub Pages）**](https://xgmt1234.github.io/novel-revision-checker/) · [**下载离线单页 HTML**](https://raw.githubusercontent.com/xgmt1234/novel-revision-checker/main/docs/index.html)（[源码](docs/index.html)） · [**下载命令行单文件**](https://raw.githubusercontent.com/xgmt1234/novel-revision-checker/main/novel_check.py) · [English README](README_EN.md) · [长篇 AI 协作工作流](docs/writing-workflow.md) · [更新日志](CHANGELOG.md)

> 把原稿和改稿放在一起，看看哪些段落几乎没动，哪些年份、金额和人物可能被改丢了。你可以点开样例，也可以下载到本地再查。

中文网文改稿交付前确定性核查工具 + 开放 Agent Skill。**命令行纯 Python 3.9+ 标准库实现、网页端原生 JavaScript 实现，零第三方运行时依赖。**

改稿交接时常见两类相反的失误：
1. **左翻车（换标点 / 拆合句沿用）**：只把句号换成逗号或分号、拆合句子，或者把导语原样塞进正文首节；
2. **右翻车（改丢事实 / 格式残留）**：大幅改写时漏掉原稿里的年份、金额、楼层编号与角色名，颠倒同句人物次序（“谁借给谁”）或增删否定词（“没签变签了”），或是残留“好的，以下是改写后的正文：”与 `**加粗**` 标记。

本工具不代写正文，只用可复算的客观数字与双栏行号定位，帮作者和编辑先把最值得回看的句子找出来。

---

## 快速开始（三种方式）

### 方式一：浏览器直接打开（无需安装 Python）

- **在线体验**：打开 **[在线核查页](https://xgmt1234.github.io/novel-revision-checker/)**，可一键加载「高重合反例」「低重合正例」与「事实复核样例（谁对谁/否定词）」。
- **完全断网离线用**：右键另存 **[离线单页 HTML](https://raw.githubusercontent.com/xgmt1234/novel-revision-checker/main/docs/index.html)**（或克隆仓库后双击 `docs/index.html`），断网即可使用。
- **隐私边界说明**：在线打开托管页会向 GitHub Pages 请求静态网页（托管方会按常规记录访问 IP），正文核查计算全部在你的浏览器本地完成，无后端上传。**注意：`--html` 导出的高亮报告包含正文摘录，请勿直接贴到公开 Issue；反馈误报请使用 `--feedback-summary` 或网页里的「脱敏反馈摘要」。**

### 方式二：命令行零依赖直跑（适合批量整卷与脚本接入）

只需系统自带 Python 3.9+，无需 `pip install` 任何第三方包：

```bash
# 1. 按改稿任务对照核查（--task 可选 proofread 校对 / polish 润色 / rewrite 重写；不传则仅报客观重合区间）
python3 novel_check.py examples/ch01_fake_revision.txt \
  --original examples/ch01_original.txt \
  --task rewrite \
  --style-ref examples/style_reference.txt \
  --keep-terms "陈屿,周伯" \
  --builtin-wordlist \
  --html report.html

# 2. 校对模式：允许高重合保留原句（自动忽略配置文件中的相似率上限），专注查漏字、丢数字与格式残留
python3 novel_check.py 校对稿.txt --original 原稿.txt --task proofread --fail-on-blocking

# 3. 交付门禁：字数不足、综合相似率超标、常见套话过密或存在硬退化时返回退出码 1
python3 novel_check.py examples/ch01_good_revision.txt \
  --original examples/ch01_original.txt \
  --task rewrite \
  --min-chars 400 --max-verbatim-rate 0.2 --max-ai-density 8.0 --fail-on-blocking

# 4. 多章目录批量核查（按文件名或章号唯一配对原文；缺配或同章多候选会明确标为失败，绝不假通过）
python3 novel_check.py ./revised_chapters/ --original-dir ./original_chapters/ \
  --task rewrite --min-chars 2100 --max-verbatim-rate 0.25 --fail-on-blocking --html batch_report.html

# 5. 导出零正文泄露的脱敏反馈摘要（不含文件名、路径、正文摘录、人名、具体数字与词表原词）
python3 novel_check.py 改稿.txt --original 原稿.txt --feedback-summary
```

如需在本地环境安装 `novel-check` 命令（打包产物已内置 `platform_review_hints.json` 词表）：

```bash
pip install --no-deps .
novel-check --version
```

### 方式三：作为开放 Agent Skill 装进 Codex / Claude Code / Cursor

仓库根目录包含 [`SKILL.md`](SKILL.md) 与 [`agents/openai.yaml`](agents/openai.yaml)：

```bash
npx skills add xgmt1234/novel-revision-checker
# 或手动克隆到技能目录
git clone https://github.com/xgmt1234/novel-revision-checker.git ~/.agents/skills/novel-revision-checker
```

---

## 核查能力一览

| 维度 | 具体检查项 | 解决什么真问题 |
| :--- | :--- | :--- |
| **任务视角解释 (`--task`)** | `proofread`（校对）/ `polish`（润色）/ `rewrite`（重写）；未选时只报客观重合区间 | 同一份高重合稿在校对模式下不被催着重写，润色与重写各看重点 |
| **左门禁：字面重合与复述** | 逐句精确相同率 + 去标点照搬 + 模糊匹配（`SequenceMatcher`，默认 `≥0.85`，CLI 与网页算法对齐）+ **6-gram 字面覆盖率** + 最长连续相同片段 + **导语/正文首节查重**（带双边行号与手动导语段数） | 识别只换标点、拆合句号（含中文弯引号对话合句）或把导语塞回正文首节的沿用 |
| **右门禁：事实留存与双栏并排定位** | 关键数字留存（支持 `一九九八年`↔`1998年`、`二〇〇八年`↔`2008年`、`三万两`↔`3万两`）+ 必保专名与高频人名核对 + **双栏「关键事实与变更并排复核」**（数字变更、专名缺失、**同句人物次序对调“谁对谁”**、**子句否定词增删“没签变签了”**，无可靠对应时标为`待定位`） | 不用拿到报告后再自己翻两份稿子找句子，直接并排核对原稿行与改稿行 |
| **硬退化阻断层** | 交付说明残留（区分正常角色对白 `"好的，妈…"` 与真残留 `"好的，以下是改写…"`）、Markdown 泄露（`**加粗**`/`###`）、大纲元话语泄露、成对标点漏闭合、章末半截断章 | 配合 `--fail-on-blocking` 拦住低级交稿事故，同时不误伤日常口语对白 |
| **节奏、样章对照与脱敏反馈** | 句长突发性（`CV = 标准差/均值`）、`--style-ref` 作者样章对照、不重叠常见表达千字密度、可扩展提示词表、`--feedback-summary` 零正文泄露反馈摘要 | 对照作者自己的样章找节奏偏差；遇到误报时无需暴露书名与正文即可反馈 |

---

## 实测效果对比（仓库内置样例可直接复现）

使用 [`examples/ch01_original.txt`](examples/ch01_original.txt) 对照反例 [`examples/ch01_fake_revision.txt`](examples/ch01_fake_revision.txt)（`--task rewrite --style-ref examples/style_reference.txt --keep-terms "陈屿,周伯"`）：

```text
任务视角 [重写]: 重写模式：重点确认高重合段落是否完成了预期改写，同时防止重写改丢设定与因果。
  > 先清理 3 项硬退化阻断（聊天残留/Markdown/漏闭合标点/断章）
  > 当前综合重合率 51.1% 偏高，存在大段沿用或仅换标点合句现象
  > 重写幅度较大时，请逐条核对 5 处数字、专名、人物次序与否定词定位
  > 消除 1 处导语与正文首节重复
字数（去空白）: 435
句子数: 17  平均句长: 25.6字  句长突发性(CV): 0.506 (标准差 12.8字)
对话占比: 18.9%
原文字数: 444  篇幅变化: -2.0%  对话占比变化: -22.3%
与原文逐句相同: 2/17 = 11.8%  近抄/换标点: 1 (5.9%)  6-gram字面覆盖: 51.1%  综合相似率: 51.1%  → 高重合沿用（未完成实质重写）
最长连续相同片段: 35字 （「坐在高柜后头翻账本，老花镜滑到鼻尖上，听见门响也没抬头。“打烊了，明天」)
  - L12 [相似96%] **陈屿**把那半张当票递上高柜——“当年老爷子在这儿存的东西，票根上写着三万两旧账，还有暗格的编号。”
疑似丢失原稿数字: 1998年、第七层、三年、三天
缺失指定专名/术语: 周伯
关键事实与变更并排复核 (5，请人工核对谁对谁/否定词/因果):
  # [关键数字缺失或变更] 原稿L3 ↔ 改稿L4 (原稿「1998年」未在改稿保留)
      原稿: 1998年秋末，暴雨把老城南街的青石板砸得发白。
      改稿: 暴雨把老城南街的青石板砸得发白，陈屿攥着半张发黄的当票站在典当行木门前。
  # [关键数字缺失或变更] 原稿L7 ↔ 改稿L12 (原稿「第七层」未在改稿保留)
      原稿: 陈屿把那半张当票递上高柜，“当年老爷子在这儿存的东西，票根上写着三万两旧账，还有第七层暗格的编号。”
      改稿: **陈屿**把那半张当票递上高柜——“当年老爷子在这儿存的东西，票根上写着三万两旧账，还有暗格的编号。”
  # [关键数字缺失或变更] 原稿L13 ↔ 改稿待定位 (原稿「三年」未在改稿保留)
      原稿: “三年前街口失火，老账房烧成空壳，可这半张票根上的朱砂印还是新的。
      改稿: （未找到可靠对应句，请回看上下文）
  # [关键数字缺失或变更] 原稿L17 ↔ 改稿待定位 (原稿「三天」未在改稿保留)
      原稿: 周伯说道，“盯上这笔账的人，已经绕着巷口转了三天。”
      改稿: （未找到可靠对应句，请回看上下文）
  # [专名/人物缺失定位] 原稿L5 ↔ 改稿L10 (原稿「周伯」在改稿中未出现)
      原稿: 周伯坐在高柜后头翻账本，老花镜滑到鼻尖上，听见门响也没抬头。
      改稿: 屋里只亮着一盏黄灯泡；老人坐在高柜后头翻账本，老花镜滑到鼻尖上，听见门响也没抬头。
复核提醒: 字面重合与数字留存不能证明情节保真，仍需人工复核人物施受关系、否定词与因果。
内部重复句: 0
导语/正文首节重复: 1
  - L4↔L8 (100%) 暴雨把老城南街的青石板砸得发白，陈屿攥着半张发黄的当票站在典当行木门前。
情绪标签: 冷冷地说道×1
「不是…而是…」: 1  否定排比: 1  破折号: 1  省略号: 0  短段落(≤30字一句一段): 2/12 (最长连击 1)
预告片式收尾: 属于他的时代×1、才刚刚开始×1
常见套话/表达命中 (22.99/千字): 缓缓×1、眼中闪过×1、深吸一口气×1、空气仿佛凝固×1、微微×1、嘴角勾起一抹×1、心中掀起惊涛骇浪×1、死死×1、顿时×1、心头一沉×1
风格参照对照: 句长 25.6(Δ+1.4)  突发性CV 0.506(Δ-0.224)  对话 18.9%(Δ-8.9%)  套话密度 22.99(Δ+22.99)
  ~ 句长起伏(CV)明显低于样章，节奏偏均匀
  ~ AI腔千字密度高于样章 2 次以上
硬退化阻断项 (3):
  ! [chat_residue] L1 疑似AI对话/草稿残留: 好的，
  ! [markdown_leak] L12 正文残留 Markdown 加粗符号 **
  ! [meta_discourse] L18 疑似大纲/元话语漏入正文: 前文提到
```

同一原稿对照低重合改稿 [`examples/ch01_good_revision.txt`](examples/ch01_good_revision.txt)（`--task rewrite --min-chars 400 --max-verbatim-rate 0.2 --fail-on-blocking`，退出码 `0`；网页端与 CLI 均算得 `2.1%`）：

```text
任务视角 [重写]: 重写模式：重点确认高重合段落是否完成了预期改写，同时防止重写改丢设定与因果。
  > 字面重合度低且未检出明显数字/专名遗漏，请人工通读确认剧情因果连贯
字数（去空白）: 545
句子数: 19  平均句长: 28.7字  句长突发性(CV): 0.514 (标准差 14.7字)
对话占比: 34.7%
原文字数: 444  篇幅变化: +22.7%  对话占比变化: -6.5%
与原文逐句相同: 0/19 = 0.0%  近抄/换标点: 0 (0.0%)  6-gram字面覆盖: 2.1%  综合相似率: 2.1%  → 大幅重写
最长连续相同片段: 11字 （「了，第七层暗格的铜钥匙」)
复核提醒: 字面重合与数字留存不能证明情节保真，仍需人工复核人物施受关系、否定词与因果。
内部重复句: 0
「不是…而是…」: 0  否定排比: 0  破折号: 2  省略号: 0  短段落(≤30字一句一段): 1/9 (最长连击 1)
常见套话/表达命中 (1.83/千字): 瞬间×1
```

---

## 如何理解结果与能力边界

1. **不同改稿任务目标不同**：校对、润色、重写对字面重合率的预期完全不同。高重合可能是作者刻意保留的关键对白，低重合也可能改丢了设定或颠倒了因果。未指定 `--task` 时，文本与网页报告仅展示客观重合区间（JSON 输出保留 `verdict` 字段以兼容旧脚本）。
2. **字面核查不能替代语义裁决**：双栏「关键事实与变更并排复核」会尽力提示同句人物次序变化（如“陈屿借给周伯”变“周伯借给陈屿”）与子句否定词增删（如“没签字”变“签了字”），但它仍是基于规则与相似度配对的定位辅助，不能证明任意改写的情节保真，最终裁决始终在作者手中。
3. **词表命中不等于 AI 鉴定或平台判罚**：“常见套话/表达”与 `--builtin-wordlist` 仅按行定位文本供作者和编辑取舍，**不能判断文本是否由 AI 生成，也不代表任何网文平台的官方审核红线或判罚结论**。
4. **绝不把未执行的检查标为通过**：空改稿、明确要求对照（`--original` / `--original-dir`）却缺配、同章号存在多个候选原稿、或遇到空原稿时，均会计为失败并返回非零退出码。单稿模式下，仅来自 `.novel-check.toml` 的对照项会提示跳过；命令行显式传入 `--max-verbatim-rate` 或 `--keep-terms` 则必须提供原稿。数字与专名缺失默认作为人工复核提醒，不直接硬拦截。

## 指标与阈值说明

- **综合相似率 `effective_copy_rate`**：取「逐句精确相同 + 去标点/高相似近抄句率」与「6-gram 去标点字面覆盖率」的较大值。6 字窗口可避开多数 2–5 字人名和常见短词，同时抓出改标点拆合句的大段沿用。
- **模糊匹配与导语查重默认阈值 `0.85`**：命令行与网页核查器均采用去标点骨架 + `SequenceMatcher` 比率，在中文常见句长下仅替换 1–3 字或语气词时通常落在 `0.85–1.0`。
- **单段过长提醒 `300 字`**：项目自定的版式阅读提醒，具体分段取舍由作者根据文风决定。
- **句长突发性 `CV = 标准差 / 均值`**：量化长短句起伏，建议配合 `--style-ref` 与作者自己的满意样章对照，不必为追求高数值机械拆句。

---

## 配置文件与自定义词表

将 [`.novel-check.example.toml`](.novel-check.example.toml) 复制为工作目录下的 `.novel-check.toml` 即可配置默认任务模式、门禁阈值与必保专名（命令行参数优先级高于配置文件；Python 3.11+ 使用标准库 `tomllib`，Python 3.9–3.10 自动使用内置解析器）。内置提示词表位于 [`wordlists/platform_review_hints.json`](wordlists/platform_review_hints.json)，也可用 `--wordlist` 加载自定义 `.json` 或 `.txt` 词表。

---

## 测试与发版验收

要求 Python 3.9+，零第三方运行时依赖（可选网页一致性验收使用 Node.js）。

```bash
# 1. 运行标准库单元测试（含任务模式、双栏事实定位、脱敏摘要与网页引擎核验）
python3 -m unittest discover -s tests -v

# 2. 运行独立 16 项边界与跨端一致性验收门禁（传入构建好的 .whl 可同时验证离线安装词表）
python3 scripts/verify_revision_gate.py
```

## 配套工作流

- [长篇小说 AI 协作工作流](docs/writing-workflow.md)：从聊戏开书、本地立档、排卷试章到逐章纪律与交付核查。

## License

MIT
