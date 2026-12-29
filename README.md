# novel-revision-checker

中文网文改稿交付前核查工具。零依赖，纯 Python 标准库，本地运行，正文不出本机。

AI 改稿最常见的翻车不是改得不好，而是**根本没改**——把原文换个标点交回来，
或者字数注水、句子重复。这个工具在交付前用可核的数字把这几件事查出来。

## 检查什么

- 字数（去空白，含标点）——对照你的章节字数目标
- 与原文逐句相同的比例——判断是真改写、轻改，还是近抄
- 最长连续相同片段（字）——整段照搬会在这里现形
- 改稿内部的重复句
- AI 腔高频词计数（死死、猛地、眼中闪过……）
- 对话占比、平均句长

## 用法

```bash
# 只查改稿本身
python3 novel_check.py 改稿.txt

# 与原文对比
python3 novel_check.py 改稿.txt --original 原文.txt

# 作为交付门禁：字数不够或逐句相同率超标就报错退出
python3 novel_check.py 改稿.txt --original 原文.txt --min-chars 2100 --max-verbatim-rate 0.2

# JSON 输出，接进自己的流水线
python3 novel_check.py 改稿.txt --original 原文.txt --json
```

示例输出：

```
字数（去空白）: 2269
句子数: 112  平均句长: 20.3字
对话占比: 31.2%
原文字数: 2140
与原文逐句相同: 8/112 = 7.1%  → genuine rewrite
最长连续相同片段: 35字
内部重复句: 0
AI腔高频词: 缓缓×3、微微×2
```

判定档位：逐句相同率 ≥50% 近抄（不是改稿）、≥25% 轻改、≥5% 真改写、<5% 彻底改写。

## 要求

Python 3.9+，无第三方依赖。

## 测试

```bash
python3 -m pytest tests/   # 或直接 python3 tests/test_novel_check.py 逐个跑
```

## License

MIT

## 配套工作流

[长篇小说 AI 协作工作流](docs/writing-workflow.md)：从聊戏开书、本地立档、排卷试章到逐章纪律与交付核查。
