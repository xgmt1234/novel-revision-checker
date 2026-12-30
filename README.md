# novel-revision-checker

[![CI](https://github.com/xgmt1234/novel-revision-checker/actions/workflows/ci.yml/badge.svg)](https://github.com/xgmt1234/novel-revision-checker/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-green.svg)](https://www.python.org/)

[English README](README_EN.md) · [长篇 AI 协作工作流](docs/writing-workflow.md) · [离线网页核查器](docs/index.html) · [更新日志](CHANGELOG.md)

中文网文改稿交付前确定性核查工具 + 开放 Agent Skill。**纯 Python 3.9+ 标准库实现，零第三方依赖，本地运行，正文不出本机。**

AI 改稿最容易踩两个相反的坑：
1. **左翻车（偷懒假改 / 近抄）**：把原文换几个标点、拆合句号交回来，或者把导语原封不动塞进正文第一节；
2. **右翻车（过度脱壳 / 改崩吃书）**：为了降重复率大刀阔斧重写，却悄悄改丢了原稿里的年份、金额、层级数字、角色称谓，甚至残留“好的，以下是改写后的正文：”或 `**加粗**` 标记。

这个工具不替你写书，只做**铁面裁判员**：在交付前用可核验的客观数字和行号，把两边的翻车点一次查清。

---

## 核查能力一览

| 维度 | 具体检查项 | 解决什么真问题 |
| :--- | :--- | :--- |
| **左门禁：防假改近抄** | 逐句精确相同率 + 去标点换标点照搬 + 模糊近抄（默认 ≥0.85）+ **6-gram 字面覆盖率** + 最长连续相同片段（附原文摘录）+ **导语/正文首节查重** + 内部重复句 | 封堵 AI 改标点、拆合句号、复制导语到正文首段的伪改写 |
| **右门禁：防改崩吃书** | 原稿关键数字留存（支持 `三万两`↔`3万两` 等价换算）+ `--keep-terms` 必保专名检查 + 原稿高频角色名消失预警 + 篇幅变化与对话占比漂移 | 防止 AI 重写时把年份、钱数、楼层、人名和对话改没 |
| **硬退化阻断层** | AI 对话/说明残留（`好的，以下是…`）、Markdown 泄露（`**加粗**`/`###`）、大纲元话语泄露（`前文提到/埋下伏笔`）、成对引号/括号未闭合、章末半截断章 | 配合 `--fail-on-blocking` 在交稿前直接拦下低级发布事故 |
| **节奏、文风与平台体检** | **句长突发性（CV 标准差/均值）**、不重叠 AI 腔千字密度、情绪标签、`不是…而是…`、否定排比、预告片式收尾、超 300 字砖墙段、连续短碎段连击、**`--style-ref` 作者样章偏差对照**、可扩展平台审核提示词表 | 量化平台审核与读者体感最敏感的“句长像码砖头”“AI 套话堆积”与版式硬伤 |
| **工程与易用性** | 多章目录批量核查（`--original-dir` 支持按文件名或章号自动配对）、**单文件 HTML 差异高亮报告**（`--html`）、跨版本 `.novel-check.toml` 默认配置、Windows `UTF-8-BOM / GB18030 / UTF-16` 编码自适应 | 从单章抽检平滑升级到整卷验收与自动化流水线 |

---

## 三种使用方式

### 方式一：命令行零依赖直跑（推荐）

只需系统自带 Python 3.9+，无需 `pip install` 任何第三方包：

```bash
# 1. 单章体检（含内置可扩展审核提示词表与硬退化阻断）
python3 novel_check.py 改稿.txt --builtin-wordlist --fail-on-blocking

# 2. 对照原稿双向核查（防近抄 + 防丢数字/人名）+ 生成单文件高亮 HTML 报告
python3 novel_check.py examples/ch01_fake_revision.txt \
  --original examples/ch01_original.txt \
  --style-ref examples/style_reference.txt \
  --keep-terms "陈屿,周伯" \
  --builtin-wordlist \
  --html report.html

# 3. 交付门禁：字数不足、综合相似率超标、AI腔过密或存在硬退化时返回非零退出码
python3 novel_check.py examples/ch01_good_revision.txt \
  --original examples/ch01_original.txt \
  --min-chars 400 --max-verbatim-rate 0.2 --max-ai-density 8.0 --fail-on-blocking

# 4. 多章目录批量核查（按文件名或章号自动配对原文）
python3 novel_check.py ./revised_chapters/ --original-dir ./original_chapters/ \
  --min-chars 2100 --max-verbatim-rate 0.25 --fail-on-blocking --html batch_report.html

# 5. JSON 输出，接入自己的写作/审查脚本
python3 novel_check.py 改稿.txt --original 原稿.txt --json
```

也支持以本地可编辑包形式安装 `novel-check` 命令（零第三方依赖）：

```bash
pip install --no-deps -e .
novel-check --version
```

### 方式二：作为开放 Agent Skill 装进 Codex / Claude Code / Cursor

本仓库根目录内置标准 [`SKILL.md`](SKILL.md) 与 [`agents/openai.yaml`](agents/openai.yaml)，可直接作为 AI 改稿后的确定性验收门禁：

```bash
# 通用跨 Agent 安装（Codex CLI / Claude Code / Cursor 等）
npx skills add xgmt1234/novel-revision-checker

# 或手动克隆到 Codex / Claude Code 技能目录
git clone https://github.com/xgmt1234/novel-revision-checker.git ~/.agents/skills/novel-revision-checker
```

### 方式三：浏览器纯离线核查（不懂命令行也能用）

直接双击打开本地 [`docs/index.html`](docs/index.html)（或开启 GitHub Pages 后在线打开）。所有计算 100% 在浏览器本地完成，无后端、零联网、正文绝不上传，支持导入 `.txt/.md` 与一键加载反例演示。

---

## 实测效果对比（可直接复现）

使用仓库内置样例 [`examples/ch01_original.txt`](examples/ch01_original.txt) 对照反例 [`examples/ch01_fake_revision.txt`](examples/ch01_fake_revision.txt) 的真实运行输出：

```text
字数（去空白）: 435
句子数: 17  平均句长: 25.6字  句长突发性(CV): 0.506 (标准差 12.8字)
对话占比: 18.9%
原文字数: 444  篇幅变化: -2.0%  对话占比变化: -22.3%
与原文逐句相同: 2/17 = 11.8%  近抄/换标点: 1 (5.9%)  6-gram字面覆盖: 51.1%  综合相似率: 51.1%  → near-copy: not a real revision
最长连续相同片段: 35字 （「坐在高柜后头翻账本，老花镜滑到鼻尖上，听见门响也没抬头。“打烊了，明天」)
  - L12 [相似96%] **陈屿**把那半张当票递上高柜——“当年老爷子在这儿存的东西，票根上写着三万两旧账，还有暗格的编号。”
疑似丢失原稿数字: 1998年、第七层、三年、三天
缺失指定专名/术语: 周伯
内部重复句: 0
导语/正文首节重复: 1
  - L4↔L8 (100%) 暴雨把老城南街的青石板砸得发白，陈屿攥着半张发黄的当票站在典当行木门前。
情绪标签: 冷冷地说道×1
「不是…而是…」: 1  否定排比: 1  破折号: 1  省略号: 0  短段落(≤30字一句一段): 2/12 (最长连击 1)
预告片式收尾: 属于他的时代×1、才刚刚开始×1
AI腔高频词 (22.99/千字): 缓缓×1、眼中闪过×1、深吸一口气×1、空气仿佛凝固×1、微微×1、嘴角勾起一抹×1、心中掀起惊涛骇浪×1、死死×1、顿时×1、心头一沉×1
风格参照对照: 句长 25.6(Δ+1.4)  突发性CV 0.506(Δ-0.224)  对话 18.9%(Δ-8.9%)  AI密度 22.99(Δ+22.99)
  ~ 句长起伏(CV)明显低于样章，节奏偏均匀
  ~ AI腔千字密度高于样章 2 次以上
硬退化阻断项 (3):
  ! [chat_residue] L1 疑似AI对话/草稿残留: 好的，
  ! [markdown_leak] L12 正文残留 Markdown 加粗符号 **
  ! [meta_discourse] L18 疑似大纲/元话语漏入正文: 前文提到
```

同一原稿对照合格改稿 [`examples/ch01_good_revision.txt`](examples/ch01_good_revision.txt) 的真实运行输出（`--min-chars 400 --max-verbatim-rate 0.2 --fail-on-blocking` 返回退出码 `0`）：

```text
字数（去空白）: 545
句子数: 19  平均句长: 28.7字  句长突发性(CV): 0.514 (标准差 14.7字)
对话占比: 34.7%
原文字数: 444  篇幅变化: +22.7%  对话占比变化: -6.5%
与原文逐句相同: 0/19 = 0.0%  近抄/换标点: 0 (0.0%)  6-gram字面覆盖: 2.1%  综合相似率: 2.1%  → thorough rewrite
最长连续相同片段: 11字 （「了，第七层暗格的铜钥匙」)
内部重复句: 0
「不是…而是…」: 0  否定排比: 0  破折号: 2  省略号: 0  短段落(≤30字一句一段): 1/9 (最长连击 1)
AI腔高频词 (1.83/千字): 瞬间×1
```

---

## 配置文件与自定义词表

将 [`.novel-check.example.toml`](.novel-check.example.toml) 复制为项目根目录的 `.novel-check.toml` 即可自动读取默认门禁、自定义 AI 套话与必保专名（命令行参数优先级始终高于配置文件；Python 3.11+ 使用标准库 `tomllib`，Python 3.9–3.10 自动走内置轻量解析器）。

内置审核提示词表位于 [`wordlists/platform_review_hints.json`](wordlists/platform_review_hints.json)，命中时只提示类别与行号位置，不做删改之外的价值判断；可用 `--wordlist` 加载自定义 `.json` 或 `.txt` 词表。

---

## 判定档位与阈值依据

- **综合相似率 `effective_copy_rate`**：取「逐句精确相同 + 去标点/高相似近抄句率」与「6-gram 去标点字面覆盖率」的较大值。
  - **为什么加 6-gram 覆盖率**：实测发现 AI 改稿常通过把句号改成逗号/分号（合句）或把逗号改成句号（拆句）绕过逐句比对。选择 6 字窗口可避开常见 2–5 字人名与设定专名（如“第七层暗格”），同时精准拦截大段拼贴抄写。
  - **四档判定**：`≥50%` 近抄（不是真改稿）、`≥25%` 轻改、`≥5%` 真改写、`<5%` 彻底改写。
- **模糊近抄与导语查重默认阈值 `0.85`**：在中文 15–35 字常见句长下，仅改 1–3 个字或替换语气词/标点时相似度稳定落在 `0.85–1.0`，而正常重述句子普遍低于 `0.60`。
- **单段砖墙预警 `300 字`**：对齐主流移动端网文平台对大段未分段排版的审读与完读率红线。
- **句长突发性 `CV = 标准差 / 均值`**：量化长短句交错幅度，配合 `--style-ref` 直接与作者自己的样章对照，避免用固定句长一刀切误伤个人文风。

---

## 要求与测试

要求 Python 3.9+，无第三方依赖。

```bash
# 运行标准库单元测试（推荐）
python3 -m unittest discover -s tests -v

# 或直接运行测试脚本
python3 tests/test_novel_check.py
```

## 配套工作流

- [长篇小说 AI 协作工作流](docs/writing-workflow.md)：从聊戏开书、本地立档、排卷试章到逐章纪律与交付核查。

## License

MIT
