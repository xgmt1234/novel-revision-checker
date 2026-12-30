#!/usr/bin/env python3
"""Revision QA for Chinese web-novel chapters. Zero third-party dependencies.

Two-sided revision contract & chapter health check:
- Left gate (anti-fake-revision): exact & punctuation-stripped verbatim rate,
  fuzzy near-verbatim rate, longest consecutive span (with snippet), intro/body
  duplication, internal duplicate sentences.
- Right gate (anti-drift / anti-retcon): key number retention, character/term
  retention, character-count & dialogue-ratio drift.
- Delivery health: hard degeneration blockers, brick-wall paragraphs, choppy
  short-paragraph streaks, sentence-length burstiness (CV), non-overlapping AI
  cliché density, style-reference comparison, extensible platform review hints,
  multi-chapter batch mode, .novel-check.toml config (3.9+), and standalone HTML.
"""
import argparse
import difflib
import html
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover - Python 3.9/3.10 fallback
    tomllib = None

__version__ = "0.6.0"

SENT_END = re.compile(r"(?:[。！？!?…]+|\.{3,})[”’」』\"'）】》]*")
PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)
INTRO_MARK_RE = re.compile(r"^(?:【?\s*(?:导语|简介|引子|楔子)\s*】?[:：]?)\s*$")
BODY_MARK_RE = re.compile(r"^(?:【?\s*正文\s*】?[:：]?|第[零一二三四五六七八九十百千万\d]+[章节回].*|[-—=*]{3,})\s*$")
CHAPTER_NUM_RE = re.compile(r"(?:第([零一二两三四五六七八九十百千万\d]+)[章节回]|(?:ch|chapter|c)?[_\-\s]?(\d+))", re.I)

AI_MARKERS = [
    "死死", "猛地", "严严实实", "不禁", "缓缓", "微微", "淡淡", "仿佛", "宛如",
    "瞬间", "顿时", "心中一震", "嘴角勾起", "眼中闪过", "深吸一口气", "空气仿佛凝固",
    "瞳孔骤缩", "嘴角勾起一抹", "心中掀起惊涛骇浪", "心头一沉", "众人震惊",
    "倒吸一口凉气", "全场鸦雀无声", "不由自主", "情不自禁",
]
EMOTION_TAGS = ["怒道", "悲痛欲绝", "娇嗔", "冷冷地说道", "淡淡地说道", "愤怒地说道", "激动地说道"]
TRAILER_ENDINGS = [
    "才刚刚开始", "没人知道", "一切都变了", "命运的齿轮",
    "真正的较量", "风暴才刚刚", "属于他的时代", "属于她的时代",
]
CHAT_RESIDUE_RE = re.compile(
    r"(?:(?:好的|当然可以)[，,。!！]\s*(?=以下是|这里是|我将为你(?:修改|润色|改写)|已经为你)|"
    r"以下是(?:改写|修改|润色)|改写如下|修改说明[:：]|"
    r"润色后的?正文|作为一个?AI|(?:如果你需要|我可以帮你)(?:继续|进一步)?(?:改写|润色|扩写|改稿|调整)|"
    r"希望这版(?:改稿|改写|润色)符合|\[待补充\]|\[此处[^\]]{0,15}\]|\bTODO\b|\bTBD\b)"
)
META_DISCOURSE_RE = re.compile(
    r"(?:前文提到|上一?章(?:提到|所述|中)|本章主要|此处埋下伏笔|伏笔待回收|后续剧情将|（注[:：]|\(注[:：])"
)
NUMBER_TOKEN_RE = re.compile(
    r"第?[零〇一二两三四五六七八九]{4}年"
    r"|[零〇一二三四五六七八九]{2,6}(?:年|号|室|房)"
    r"|第[零一二两三四五六七八九十百千万\d]+[章回卷层重阶境级排号楼名次天年]"
    r"|\d+(?:\.\d+)?[万千百亿]+(?:年|月|日|天|岁|两|钱|文|元|块|层|重|阶|境|级|品|米|里|丈|斤|人|名|个|次|倍|成|号|楼)?"
    r"|\d+(?:\.\d+)?(?:%|年|月|日|天|岁|时|刻|两|钱|文|元|块|层|重|阶|境|级|品|米|里|丈|寸|斤|人|名|个|次|倍|成|号|楼)"
    r"|\d{2,}"
    r"|[零一二两三四五六七八九十百千万亿]+?(?:两|年|月|日|天|岁|元|块|层|重|阶|境|级|品|米|里|丈|斤|倍|成)"
)
NAME_CANDIDATE_RE = re.compile(
    r"(?:^|[，。！？：；“”「」『』\s])([\u4e00-\u9fff]{2,3})(?=说道|冷笑|低声|问道|笑道|叹道|沉默|转身|抬头|皱眉|盯着|看着|点头|摇头|开口|哼道|喊道|喝道)"
)
REL_PARTICIPANT_RE = re.compile(
    r"([\u4e00-\u9fff]{2,4}?)(?:借给|欠了?|交给|递给|塞给|送给|卖给|还给|退给|输给|嫁给|娶了?|杀了?|救了?|骗了?|害了?|帮了?|告诉|答应|拒绝|盯着|看着|撞上|推开|拦住|扶起|转向|看向)([\u4e00-\u9fff]{2,4})"
)
BA_PARTICIPANT_RE = re.compile(
    r"([\u4e00-\u9fff]{2,4}?)(?:把|将)[^，。！？；：“”\n]{1,10}?(?:借给|交给|递给|塞给|送给|卖给|还给|退给|推给|留给)([\u4e00-\u9fff]{2,4})"
)
PREP_PARTICIPANT_RE = re.compile(
    r"([\u4e00-\u9fff]{2,4}?)(?:向|对|跟|朝|冲|替|被)([\u4e00-\u9fff]{2,4}?)(?:借|欠|要|说|道|问|笑|吼|喊|点头|摇头|低头|道歉|道谢|行礼|出手|动手|骗|杀|救|害|推|拦)"
)
NON_NAME_CHARS = set("的了着过地得把被让给对跟与在到替帮朝往将这那哪谁什怎几多少很更最太真好只又也还就便才却但而")
BENIGN_NEG_RE = re.compile(
    r"不禁|不由(?:自主|得)?|不错|不少|不过|不但|不仅|不论|不管|不久|不料|不妨|不顾|不觉|不知不觉|"
    r"好不容易|差不多|说不定|巴不得|恨不得|舍不得|怪不得|怨不得|对不起|了不起|有没有|"
    r"未来|未时|未央|辛未|癸未|乙未|丁未|己未|"
    r"淹没|吞没|沉没|覆没|出没|隐没|埋没|湮没|没收|没入|没膝|没顶|"
    r"别人|别的|别处|别样|告别|离别|分别|道别|辞别|送别|诀别|阔别|久别|"
    r"特别|个别|级别|类别|性别|差别|区别|鉴别|识别|判别|辨别|别墅|别院|别馆|别业|别针|"
    r"([\u4e00-\u9fff])不\1|([\u4e00-\u9fff])没\2"
)
NEG_TOKEN_RE = re.compile(r"未曾|从未|并非|并不是|没有|没|不|未|别|勿|毫无|并无|绝无")
TASK_CHOICES = ("proofread", "polish", "rewrite")
TASK_LABELS = {"proofread": "校对", "polish": "润色", "rewrite": "重写"}
NAME_STOPWORDS = {
    "他们", "她们", "我们", "你们", "自己", "众人", "大家", "对方", "来人",
    "男人", "女人", "少年", "少女", "老人", "青年", "中年", "掌柜", "小二",
    "先生", "小姐", "大人", "公子", "姑娘", "心中", "眼中", "嘴角", "眉头",
    "声音", "目光", "眼神", "突然", "忽然", "缓缓", "微微", "淡淡", "死死",
    "猛地", "连忙", "随即", "立刻", "顿时", "不禁", "不由", "随后", "只见",
    "此时", "此刻", "这时", "那人", "此人", "有人", "无人", "所有人", "旁人",
}
ZH_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
ZH_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000, "亿": 100000000}
_HERE = Path(__file__).resolve().parent
_DATA = _HERE / "_novel_revision_checker_data"
DEFAULT_WORDLIST = (_DATA if _DATA.is_dir() else _HERE / "wordlists") / "platform_review_hints.json"


def read_text_auto(path: Path) -> str:
    """Read text supporting UTF-8/UTF-8-BOM, UTF-16, and GB18030/GBK."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        for enc in ("utf-8-sig", "gb18030"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = raw.decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", text)


def strip_punct(text: str) -> str:
    return PUNCT_RE.sub("", text)


def split_sentences_with_lines(text: str, min_len: int = 4) -> list:
    """Split text into (line_no, normalized_sentence) pairs preserving closing quotes and ellipses."""
    result = []
    for line_no, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line:
            continue
        pos = 0
        for m in SENT_END.finditer(line):
            seg = normalize(line[pos:m.end()])
            if len(seg) >= min_len:
                result.append((line_no, seg))
            pos = m.end()
        if pos < len(line):
            seg = normalize(line[pos:])
            if len(seg) >= min_len:
                result.append((line_no, seg))
    return result


def sentences(text: str) -> list:
    return [s for _, s in split_sentences_with_lines(text)]


def count_non_overlapping(text: str, words: list) -> dict:
    """Count occurrences preferring longest match so nested phrases are not double-counted."""
    ordered = sorted({w for w in words if w}, key=len, reverse=True)
    if not ordered:
        return {}
    pat = re.compile("|".join(re.escape(w) for w in ordered))
    return dict(Counter(m.group(0) for m in pat.finditer(text)))


def longest_common_span_detail(a: str, b: str) -> tuple:
    """Longest common substring (length, snippet) via suffix automaton over the shorter string."""
    if not a or not b:
        return 0, ""
    if len(a) > len(b):
        a, b = b, a
    link, length, nexts, last = [-1], [0], [{}], 0
    for ch in a:
        cur = len(length)
        length.append(length[last] + 1)
        link.append(0)
        nexts.append({})
        p = last
        while p != -1 and ch not in nexts[p]:
            nexts[p][ch] = cur
            p = link[p]
        if p == -1:
            link[cur] = 0
        else:
            q = nexts[p][ch]
            if length[p] + 1 == length[q]:
                link[cur] = q
            else:
                clone = len(length)
                length.append(length[p] + 1)
                link.append(link[q])
                nexts.append(dict(nexts[q]))
                while p != -1 and nexts[p].get(ch) == q:
                    nexts[p][ch] = clone
                    p = link[p]
                link[q] = link[cur] = clone
        last = cur
    best = run = best_end = state = 0
    for idx, ch in enumerate(b):
        if ch in nexts[state]:
            state = nexts[state][ch]
            run += 1
        else:
            while state != -1 and ch not in nexts[state]:
                state = link[state]
            if state == -1:
                state = run = 0
                continue
            run = length[state] + 1
            state = nexts[state][ch]
        if run > best:
            best, best_end = run, idx + 1
    return best, b[best_end - best:best_end]


def longest_common_span(a: str, b: str) -> int:
    return longest_common_span_detail(a, b)[0]


def _bigrams(s: str) -> set:
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) >= 2 else {s}


def sentence_similarity(skel_a: str, skel_b: str, bg_a: set, bg_b: set, threshold: float) -> float:
    if not skel_a or not skel_b:
        return 0.0
    if skel_a == skel_b:
        return 1.0
    la, lb = len(skel_a), len(skel_b)
    if min(la, lb) / max(la, lb) < max(0.0, threshold - 0.15):
        return 0.0
    if bg_a and bg_b:
        if (2 * len(bg_a & bg_b)) / (len(bg_a) + len(bg_b)) < max(0.0, threshold - 0.25):
            return 0.0
    return difflib.SequenceMatcher(None, skel_a, skel_b).ratio()


def ngram_copy_coverage(revised: str, original: str, n: int = 6) -> float:
    """Fraction of punctuation-stripped chars covered by n-grams copied verbatim from original."""
    rs, os_ = strip_punct(revised), strip_punct(original)
    if len(rs) < n or len(os_) < n:
        return 0.0
    og = {os_[i:i + n] for i in range(len(os_) - n + 1)}
    cov = [False] * len(rs)
    for i in range(len(rs) - n + 1):
        if rs[i:i + n] in og:
            cov[i:i + n] = [True] * n
    return round(sum(cov) / len(rs), 3)


def _zh_to_int(s: str):
    if s.isdigit():
        return int(s)
    total = section = num = 0
    for ch in s:
        if ch in ZH_DIGITS:
            num = ZH_DIGITS[ch]
        elif ch in ZH_UNITS:
            unit = ZH_UNITS[ch]
            if unit >= 10000:
                section = (section + (num or (1 if section == 0 else 0))) * unit
                total += section
                section = num = 0
            else:
                section += (num or 1) * unit
                num = 0
        else:
            return None
    return total + section + num


def _canonical_num(tok: str) -> str:
    pos_digits = re.fullmatch(r"(第?)([零〇一二两三四五六七八九]{2,6})(年|号|室|房)", tok)
    if pos_digits:
        digits = "".join(str(ZH_DIGITS[ch]) for ch in pos_digits[2])
        return f"{pos_digits[1]}{int(digits)}{pos_digits[3]}"
    m = re.match(
        r"^(第?)(\d+(?:\.\d+)?|[零一二两三四五六七八九十百千万亿]+?)([万千百亿]?)"
        r"(%|年|月|日|天|岁|时|刻|两|钱|文|元|块|层|重|阶|境|级|品|米|里|丈|寸|斤|人|名|个|次|倍|成|号|楼|章|回|卷|排)?$",
        tok,
    )
    if not m:
        return tok
    prefix, body, mag, suffix = m.groups()
    suffix = suffix or ""
    if body.replace(".", "", 1).isdigit():
        num = float(body) * (ZH_UNITS[mag] if mag in ZH_UNITS else 1)
        val_str = str(int(num)) if num.is_integer() else f"{num:g}"
        return f"{prefix}{val_str}{suffix}"
    val = _zh_to_int(body + mag)
    return f"{prefix}{val}{suffix}" if val is not None else tok


def extract_key_numbers(text: str) -> dict:
    found = {}
    for m in NUMBER_TOKEN_RE.finditer(text):
        tok = m.group(0)
        if len(tok) == 2 and tok[0] in ("一", "两") and tok[1] in ("天", "年", "次", "个", "人", "声", "瞬", "刻"):
            continue
        found.setdefault(_canonical_num(tok), tok)
    return found


def check_intro_duplication(text: str, threshold: float = 0.85, intro_paragraphs: int = 0) -> list:
    """Detect exact or near-duplicate sentences between lead/intro and opening body section."""
    paras = [(i, line.strip()) for i, line in enumerate(text.splitlines(), 1) if line.strip()]
    if len(paras) < 2:
        return []
    split_idx = None
    if intro_paragraphs > 0:
        split_idx = min(intro_paragraphs, len(paras) - 1)
    else:
        saw_intro = False
        for idx, (_, content) in enumerate(paras):
            if INTRO_MARK_RE.match(content):
                saw_intro = True
                continue
            if idx > 0 and BODY_MARK_RE.match(content):
                split_idx = idx
                break
        if split_idx is None and saw_intro:
            split_idx = min(2, len(paras) - 1)
        elif split_idx is None and len(paras) >= 4:
            split_idx = 2
    if split_idx is None:
        return []

    def _collect(part, skip_re):
        out = []
        for ln, content in part:
            if skip_re.match(content):
                continue
            for _, s in split_sentences_with_lines(content, min_len=6):
                sk = strip_punct(s)
                if len(sk) >= 6:
                    out.append((ln, s, sk, _bigrams(sk)))
        return out

    intro_sents = _collect(paras[:split_idx], INTRO_MARK_RE)
    body_sents = _collect(paras[split_idx:split_idx + 20], BODY_MARK_RE)
    hits = []
    for iln, isent, isk, ibg in intro_sents:
        best = None
        for bln, bsent, bsk, bbg in body_sents:
            sim = sentence_similarity(isk, bsk, ibg, bbg, threshold)
            if sim >= threshold and (best is None or sim > best[0]):
                best = (sim, bln, bsent)
        if best:
            hits.append({
                "intro_line": iln, "body_line": best[1], "similarity": round(best[0], 3),
                "intro_sentence": isent[:80], "body_sentence": best[2][:80],
            })
    return hits


def check_hard_degeneration(text: str) -> tuple:
    """Detect delivery-blocking accidents and formatting warnings."""
    blockers, warnings = [], []
    lines = text.splitlines()
    for ln, raw in enumerate(lines, 1):
        s = raw.strip()
        if not s:
            continue
        m_chat = CHAT_RESIDUE_RE.search(s)
        if m_chat:
            blockers.append({"code": "chat_residue", "line": ln, "detail": f"疑似AI对话/草稿残留: {m_chat.group(0)}"})
        if re.search(r"\*\*[^*\n]{1,40}\*\*", s):
            blockers.append({"code": "markdown_leak", "line": ln, "detail": "正文残留 Markdown 加粗符号 **"})
        if re.match(r"^#{2,6}\s+", s):
            blockers.append({"code": "markdown_leak", "line": ln, "detail": f"正文残留 Markdown 标题: {s[:30]}"})
        m_meta = META_DISCOURSE_RE.search(s)
        if m_meta:
            blockers.append({"code": "meta_discourse", "line": ln, "detail": f"疑似大纲/元话语漏入正文: {m_meta.group(0)}"})
        char_len = len(normalize(s))
        if char_len > 300:
            warnings.append({"code": "brick_wall_paragraph", "line": ln, "detail": f"单段过长({char_len}字 > 300字)，影响阅读与审核"})

    for left, right in [("“", "”"), ("「", "」"), ("『", "』"), ("（", "）"), ("【", "】")]:
        lc, rc = text.count(left), text.count(right)
        if lc != rc:
            blockers.append({"code": "unmatched_pair", "line": 0, "detail": f"成对标点 {left}{right} 不成对（左{lc} / 右{rc}）"})

    non_empty = [(ln, raw.strip()) for ln, raw in enumerate(lines, 1) if raw.strip()]
    if non_empty and len(normalize(text)) >= 50:
        last_ln, last_line = non_empty[-1]
        if last_line[-1] not in "。！？!?…”’」』\"'）】》~—.":
            blockers.append({"code": "abrupt_truncation", "line": last_ln, "detail": f"章末疑似半截断章（未以标点收尾）: ...{last_line[-24:]}"})

    max_streak = cur_streak = 0
    for _, content in non_empty:
        if len(sentences(content)) == 1 and len(normalize(content)) <= 30:
            cur_streak += 1
            max_streak = max(max_streak, cur_streak)
        else:
            cur_streak = 0
    if max_streak >= 5:
        warnings.append({"code": "short_para_streak", "line": 0, "detail": f"连续 {max_streak} 段一句一段短碎段（电报体节奏偏强）"})
    return blockers, warnings, max_streak


def load_wordlist(path: Path) -> dict:
    """Load categorized review wordlist from JSON or plain text (term or category:term)."""
    raw = read_text_auto(path)
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        return {k: [str(x) for x in v if str(x).strip()] for k, v in data.items() if not k.startswith("_") and isinstance(v, list)}
    groups = {}
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if ":" in s or "：" in s:
            cat, term = re.split(r"[:：]", s, maxsplit=1)
            cat, term = cat.strip() or "自定义提示", term.strip()
        else:
            cat, term = "自定义提示", s
        if term:
            groups.setdefault(cat, []).append(term)
    return groups


def scan_wordlist(text: str, wordlist: dict) -> list:
    hits = []
    for ln, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        for cat, terms in wordlist.items():
            for term in terms:
                idx = line.find(term)
                if idx != -1:
                    lo, hi = max(0, idx - 12), min(len(line), idx + len(term) + 16)
                    hits.append({"category": cat, "term": term, "line": ln, "snippet": line[lo:hi]})
    return hits


def _parse_toml_fallback(text: str) -> dict:
    """Zero-dependency flat TOML subset parser for Python 3.9/3.10."""
    data, buf_key, buf_vals = {}, None, []

    def _strip_comment(line: str) -> str:
        in_q = None
        for i, ch in enumerate(line):
            if ch in ('"', "'") and (i == 0 or line[i - 1] != "\\"):
                in_q = None if in_q == ch else (ch if in_q is None else in_q)
            elif ch == "#" and in_q is None:
                return line[:i]
        return line

    def _parse_scalar(val: str):
        v = val.strip()
        if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
            return v[1:-1]
        if v.lower() in ("true", "false"):
            return v.lower() == "true"
        try:
            return float(v) if "." in v else int(v)
        except ValueError:
            return v

    for raw in text.splitlines():
        line = _strip_comment(raw).strip()
        if not line or (line.startswith("[") and line.endswith("]") and "=" not in line):
            continue
        if buf_key is not None:
            buf_vals.append(line)
            if "]" in line:
                joined = " ".join(buf_vals)
                inner = joined[joined.find("[") + 1:joined.rfind("]")]
                data[buf_key] = [_parse_scalar(x) for x in re.findall(r'"[^"]*"|\'[^\']*\'|[^,\s]+', inner)]
                buf_key, buf_vals = None, []
            continue
        if "=" not in line:
            continue
        k, v = [p.strip() for p in line.split("=", 1)]
        if v.startswith("["):
            if "]" in v:
                inner = v[1:v.rfind("]")]
                data[k] = [_parse_scalar(x) for x in re.findall(r'"[^"]*"|\'[^\']*\'|[^,\s]+', inner)]
            else:
                buf_key, buf_vals = k, [v]
        else:
            data[k] = _parse_scalar(v)
    return data


def load_config(path: Path) -> dict:
    raw = read_text_auto(path)
    parsed = tomllib.loads(raw) if tomllib is not None else _parse_toml_fallback(raw)
    flat = {}
    for k, v in parsed.items():
        if isinstance(v, dict):
            flat.update(v)
        else:
            flat[k] = v
    return flat


def compare_style(report: dict, ref_text: str, extra_ai_markers: list = None, ignore_ai_markers: list = None) -> dict:
    """Compare chapter prose metrics against an author-approved reference passage."""
    ref = analyze(ref_text, extra_ai_markers=extra_ai_markers, ignore_ai_markers=ignore_ai_markers)
    keys = ["avg_sentence_chars", "sentence_len_cv", "dialogue_ratio", "short_para_ratio", "ai_marker_density_per_1k"]
    metrics = {
        k: {"revised": report[k], "reference": ref[k], "delta": round(report[k] - ref[k], 3)}
        for k in keys
    }
    notes = []
    if metrics["sentence_len_cv"]["delta"] <= -0.12:
        notes.append("句长起伏(CV)明显低于样章，节奏偏均匀")
    if abs(metrics["dialogue_ratio"]["delta"]) >= 0.15:
        notes.append("对话占比与样章偏差超过 15 个百分点")
    if metrics["ai_marker_density_per_1k"]["delta"] >= 2.0:
        notes.append("AI腔千字密度高于样章 2 次以上")
    if abs(metrics["avg_sentence_chars"]["delta"]) >= 6.0:
        notes.append("平均句长与样章相差 6 字以上")
    return {"metrics": metrics, "notes": notes}


def _has_negation(sent: str) -> bool:
    cleaned = BENIGN_NEG_RE.sub("", sent)
    return len(NEG_TOKEN_RE.findall(cleaned)) % 2 == 1


def _detect_negation_flip(orig_sent: str, rev_sent: str) -> str:
    """Compare matched clauses (>=4 chars) to detect polarity flips even inside multi-clause Chinese sentences."""
    def _clauses(s: str) -> list:
        parts = [c.strip() for c in re.split(r"[，,；;：:]", s) if len(strip_punct(c)) >= 4]
        if not parts and len(strip_punct(s)) >= 4:
            parts = [s]
        return [(c, strip_punct(c), _bigrams(strip_punct(c)), _has_negation(c)) for c in parts]

    o_cls, r_cls = _clauses(orig_sent), _clauses(rev_sent)
    if sum(1 for *_, n in o_cls if n) == sum(1 for *_, n in r_cls if n):
        return ""
    for _, osk, obg, oneg in o_cls:
        best_sim, best_rneg = 0.0, None
        for _, rsk, rbg, rneg in r_cls:
            csim = sentence_similarity(osk, rsk, obg, rbg, 0.50)
            if csim > best_sim:
                best_sim, best_rneg = csim, rneg
        if best_sim >= 0.58 and best_rneg is not None and oneg != best_rneg:
            return "原句含否定词而对应改稿未见" if oneg else "对应改稿新增否定词"
    return ""


def _collect_tracked_entities(original: str, revised: str, keep_terms: list, orig_name_counts: Counter) -> list:
    seen, out = set(), []

    def _add(tok: str):
        t = tok.strip()
        if len(t) >= 2 and t not in NAME_STOPWORDS and t not in seen:
            seen.add(t)
            out.append(t)

    def _pick_span(raw: str, from_end: bool):
        for size in (3, 2):
            if len(raw) < size:
                continue
            cand = raw[-size:] if from_end else raw[:size]
            if cand in NAME_STOPWORDS or any(ch in NON_NAME_CHARS for ch in cand):
                continue
            if cand in revised or original.count(cand) >= 2:
                _add(cand)
                return

    for t in (keep_terms or []):
        if t and t.strip() in original:
            _add(t)
    for name, _ in orig_name_counts.most_common():
        _add(name)
    masked = NUMBER_TOKEN_RE.sub("#", original)
    for rx in (REL_PARTICIPANT_RE, BA_PARTICIPANT_RE, PREP_PARTICIPANT_RE):
        for m in rx.finditer(masked):
            _pick_span(m.group(1), from_end=True)
            _pick_span(m.group(2), from_end=False)
    return out


def build_fact_review_pairs(
    orig_line_sents: list,
    rev_line_sents: list,
    original: str,
    revised: str,
    *,
    keep_terms: list,
    orig_nums: dict,
    lost_num_keys: list,
    lost_terms: list,
    suspected_lost_names: list,
    orig_name_counts: Counter,
) -> list:
    """Locate side-by-side original vs revised sentence pairs for number, entity, order, and negation changes."""
    entities = _collect_tracked_entities(original, revised, keep_terms, orig_name_counts)

    def _enrich(line_sents):
        rows = []
        for ln, s in line_sents:
            sk = strip_punct(s)
            if len(sk) < 2:
                continue
            nums = set(extract_key_numbers(s).keys())
            ents = [e for _, e in sorted((s.find(e), e) for e in entities if e in s)]
            rows.append({
                "line": ln, "sent": s, "sk": sk, "bg": _bigrams(sk),
                "nums": nums, "ents": ents, "ent_set": set(ents), "neg": _has_negation(s),
            })
        return rows

    o_rows = _enrich(orig_line_sents)
    r_rows = _enrich(rev_line_sents)

    def _best_match(orow):
        best_r, best_score, best_sim = None, 0.0, 0.0
        for rrow in r_rows:
            s_nums = len(orow["nums"] & rrow["nums"])
            s_ents = len(orow["ent_set"] & rrow["ent_set"])
            sim = sentence_similarity(orow["sk"], rrow["sk"], orow["bg"], rrow["bg"], 0.25)
            reliable = (
                sim >= 0.42
                or (s_ents >= 2 and sim >= 0.20)
                or (s_nums >= 1 and s_ents >= 1)
                or (s_nums >= 1 and sim >= 0.30)
                or (s_ents >= 1 and sim >= 0.34)
            )
            if not reliable:
                continue
            score = sim + 0.25 * min(s_nums, 2) + 0.20 * min(s_ents, 2)
            if score > best_score:
                best_r, best_score, best_sim = rrow, score, sim
        return best_r, best_sim

    pairs, seen_keys = [], set()

    def _emit(kind: str, label: str, orow: dict, rrow, detail: str):
        key = (kind, orow["line"], rrow["line"] if rrow else 0, detail)
        if key in seen_keys:
            return
        seen_keys.add(key)
        pairs.append({
            "kind": kind,
            "label": label,
            "orig_line": orow["line"],
            "rev_line": rrow["line"] if rrow else None,
            "status": "paired" if rrow else "unlocated",
            "original": orow["sent"][:100],
            "revised": rrow["sent"][:100] if rrow else None,
            "detail": detail,
        })

    # 1. Missing or altered numbers
    for nk in lost_num_keys:
        surface = orig_nums[nk]
        orow = next((row for row in o_rows if nk in row["nums"]), None)
        if orow:
            rrow, _ = _best_match(orow)
            _emit("number_change", "关键数字缺失或变更", orow, rrow, f"原稿「{surface}」未在改稿保留")

    # 2. Missing required terms or recurring character names
    for ent in list(lost_terms) + list(suspected_lost_names):
        orow = next((row for row in o_rows if ent in row["ent_set"] or ent in row["sent"]), None)
        if orow:
            rrow, _ = _best_match(orow)
            _emit("entity_missing", "专名/人物缺失定位", orow, rrow, f"原稿「{ent}」在改稿中未出现")

    # 3. Same-sentence entity order reversal ("谁对谁") and negation flips ("没签变签了")
    for orow in o_rows:
        if not orow["ents"] and not orow["nums"] and not orow["neg"]:
            continue
        rrow, sim = _best_match(orow)
        if not rrow or orow["sk"] == rrow["sk"]:
            continue
        shared = [e for e in orow["ents"] if e in rrow["ent_set"]]
        if len(shared) >= 2:
            r_shared = [e for e in rrow["ents"] if e in set(shared)]
            if shared[:2] != r_shared[:2]:
                _emit(
                    "role_order_swap",
                    "同句人物次序变化（请复核谁对谁）",
                    orow,
                    rrow,
                    f"「{shared[0]}」与「{shared[1]}」先后次序对调",
                )
        neg_detail = _detect_negation_flip(orow["sent"], rrow["sent"])
        if neg_detail:
            _emit(
                "negation_flip",
                "否定词增删变化（请复核语义是否反转）",
                orow,
                rrow,
                neg_detail,
            )

    return pairs[:20]


def _describe_overlap(effective_rate: float, task: str = "") -> tuple:
    """Return (objective_overlap_band, task_aware_display_verdict)."""
    if effective_rate >= 0.5:
        band = "字面重合 ≥ 50%"
    elif effective_rate >= 0.25:
        band = "字面重合 25%–50%"
    elif effective_rate >= 0.05:
        band = "字面重合 5%–25%"
    else:
        band = "字面重合 < 5%"

    if task == "proofread":
        disp = "校对保留原句（高重合属正常）" if effective_rate >= 0.5 else "校对改动较大（请确认未误改原意）"
    elif task == "polish":
        if effective_rate >= 0.75:
            disp = "局部微调润色"
        elif effective_rate >= 0.25:
            disp = "中度润色改写"
        else:
            disp = "大幅润色重排（请核对原意留存）"
    elif task == "rewrite":
        if effective_rate >= 0.5:
            disp = "高重合沿用（未完成实质重写）"
        elif effective_rate >= 0.25:
            disp = "轻度改写（仍有较多沿用）"
        elif effective_rate >= 0.05:
            disp = "实质重写"
        else:
            disp = "大幅重写"
    else:
        disp = band
    return band, disp


def build_task_guidance(report: dict, task: str, has_original: bool) -> dict:
    """Interpret objective metrics through the lens of proofread, polish, or rewrite tasks."""
    focus = []
    if report["blocking_issues"]:
        focus.append(f"先清理 {len(report['blocking_issues'])} 项硬退化阻断（聊天残留/Markdown/漏闭合标点/断章）")
    if task == "proofread":
        summary = "校对模式：保留原句与高重合率属正常现象，不以降低重合率为目标。"
        if has_original:
            if report.get("lost_numbers") or report.get("lost_terms") or report.get("suspected_lost_names"):
                focus.append("复核疑似缺失的原稿数字或人物专名，防止校对误删")
            if report.get("fact_review_pairs"):
                focus.append(f"并排核对 {len(report['fact_review_pairs'])} 处数字/人物次序/否定词变化")
        if not focus:
            focus.append("未见硬格式阻断或明显事实遗漏，可重点通读错别字与标点细节")
    elif task == "polish":
        summary = "润色模式：允许保留原有剧情骨架与关键对白，重点看局部表达节奏与事实保真。"
        if report["intro_body_duplicates"]:
            focus.append(f"处理 {len(report['intro_body_duplicates'])} 处导语与正文首节重复")
        if has_original and report.get("fact_review_pairs"):
            focus.append(f"并排复核 {len(report['fact_review_pairs'])} 处关键数字、专名或否定词变动")
        if report["formatting_warnings"]:
            focus.append("留意过长段落或连续一句一段短碎段的节奏呼吸")
        if report.get("style_comparison") and report["style_comparison"]["notes"]:
            focus.extend(report["style_comparison"]["notes"])
        if not focus:
            focus.append("节奏、版式与原稿事实保持平稳，可按个人语感微调常见表达")
    else:  # rewrite
        summary = "重写模式：重点确认高重合段落是否完成了预期改写，同时防止重写改丢设定与因果。"
        if has_original:
            rate = report.get("effective_copy_rate", 0.0)
            if rate >= 0.5:
                focus.append(f"当前综合重合率 {rate:.1%} 偏高，存在大段沿用或仅换标点合句现象")
            elif rate >= 0.25:
                focus.append(f"当前综合重合率 {rate:.1%}，请确认保留段落是否为作者有意锁定的台词或回环")
            if report.get("fact_review_pairs"):
                focus.append(f"重写幅度较大时，请逐条核对 {len(report['fact_review_pairs'])} 处数字、专名、人物次序与否定词定位")
        if report["intro_body_duplicates"]:
            focus.append(f"消除 {len(report['intro_body_duplicates'])} 处导语与正文首节重复")
        if not focus:
            focus.append("字面重合度低且未检出明显数字/专名遗漏，请人工通读确认剧情因果连贯")
    return {"task": task, "label": TASK_LABELS[task], "summary": summary, "focus": focus}


def analyze(
    revised: str,
    original: str = "",
    *,
    near_threshold: float = 0.85,
    intro_threshold: float = 0.85,
    intro_paragraphs: int = 0,
    extra_ai_markers: list = None,
    ignore_ai_markers: list = None,
    keep_terms: list = None,
    wordlist: dict = None,
    style_ref: str = "",
    task: str = "",
) -> dict:
    if task and task not in TASK_CHOICES:
        raise ValueError(f"Unsupported task mode: {task}")
    rev_norm = normalize(revised)
    rev_chars = len(rev_norm)
    rev_line_sents = split_sentences_with_lines(revised)
    rev_sents = [s for _, s in rev_line_sents]
    sent_lens = [len(s) for s in rev_sents]
    mean_len = sum(sent_lens) / max(len(sent_lens), 1)
    std_len = math.sqrt(sum((x - mean_len) ** 2 for x in sent_lens) / max(len(sent_lens), 1))
    cv_len = round(std_len / mean_len, 3) if mean_len > 0 else 0.0

    ignored = set(ignore_ai_markers or [])
    active_markers = [w for w in (AI_MARKERS + list(extra_ai_markers or [])) if w not in ignored]
    ai_counts = count_non_overlapping(revised, active_markers)
    ai_total = sum(ai_counts.values())
    blockers, fmt_warnings, max_short_streak = check_hard_degeneration(revised)
    intro_dups = check_intro_duplication(revised, threshold=intro_threshold, intro_paragraphs=intro_paragraphs)

    paras_non_empty = [p for p in revised.split("\n") if p.strip()]
    one_sent_paras = sum(1 for para in paras_non_empty if len(sentences(para)) == 1 and len(normalize(para)) <= 30)
    dialogue_ratio = round(
        sum(len(m) for m in re.findall(r"[“「『](.*?)[”」』]", revised, re.S)) / max(rev_chars, 1), 3
    )

    report = {
        "chars_excl_whitespace": rev_chars,
        "sentences": len(rev_sents),
        "avg_sentence_chars": round(rev_chars / max(len(rev_sents), 1), 1),
        "sentence_len_std": round(std_len, 1),
        "sentence_len_cv": cv_len,
        "sentence_len_buckets": {
            "short_le_12": sum(1 for x in sent_lens if x <= 12),
            "mid_13_30": sum(1 for x in sent_lens if 13 <= x <= 30),
            "long_gt_30": sum(1 for x in sent_lens if x > 30),
        },
        "dialogue_ratio": dialogue_ratio,
        "duplicate_sentences": [s for s, c in Counter(rev_sents).items() if c > 1],
        "intro_body_duplicates": intro_dups,
        "ai_markers": ai_counts,
        "ai_marker_total": ai_total,
        "ai_marker_density_per_1k": round(ai_total * 1000 / max(rev_chars, 1), 2),
        "emotion_tags": count_non_overlapping(revised, EMOTION_TAGS),
        "trailer_endings": count_non_overlapping(revised, TRAILER_ENDINGS),
        "not_but_pattern": len(re.findall(r"不是[^。！？\n]{0,30}而是", revised)),
        "negation_parade": len(re.findall(r"没有[^。！？\n]{1,12}[，、]没有", revised)),
        "em_dash_count": revised.count("——"),
        "ellipsis_count": revised.count("……") + revised.count("..."),
        "one_sentence_paragraphs": one_sent_paras,
        "paragraphs": len(paras_non_empty),
        "short_para_ratio": round(one_sent_paras / max(len(paras_non_empty), 1), 3),
        "max_short_para_streak": max_short_streak,
        "blocking_issues": blockers,
        "formatting_warnings": fmt_warnings,
    }

    if wordlist:
        report["review_hints"] = scan_wordlist(revised, wordlist)

    if original and original.strip() and rev_chars:
        orig_norm = normalize(original)
        orig_chars = len(orig_norm)
        orig_line_sents = split_sentences_with_lines(original)
        orig_sents_list = [s for _, s in orig_line_sents]
        orig_sent_set = set(orig_sents_list)
        orig_skels, orig_skel_map = [], {}
        for osent in orig_sents_list:
            sk = strip_punct(osent)
            if len(sk) >= 4:
                orig_skel_map.setdefault(sk, osent)
                orig_skels.append((osent, sk, _bigrams(sk)))

        exact_hits, near_hits = [], []
        for ln, rsent in rev_line_sents:
            if rsent in orig_sent_set:
                exact_hits.append({"line": ln, "sentence": rsent})
                continue
            rsk = strip_punct(rsent)
            if len(rsk) >= 4 and rsk in orig_skel_map:
                near_hits.append({"line": ln, "kind": "punct_swap", "similarity": 1.0,
                                  "revised": rsent[:80], "original": orig_skel_map[rsk][:80]})
                continue
            if len(rsk) >= 6:
                rbg, best_sim, best_orig = _bigrams(rsk), 0.0, ""
                for osent, osk, obg in orig_skels:
                    sim = sentence_similarity(rsk, osk, rbg, obg, near_threshold)
                    if sim >= near_threshold and sim > best_sim:
                        best_sim, best_orig = sim, osent
                if best_sim >= near_threshold:
                    near_hits.append({"line": ln, "kind": "near_copy", "similarity": round(best_sim, 3),
                                      "revised": rsent[:80], "original": best_orig[:80]})

        span_len, span_text = longest_common_span_detail(rev_norm, orig_norm)
        n_sents = max(len(rev_sents), 1)
        verbatim_rate = round(len(exact_hits) / n_sents, 3)
        near_rate = round(len(near_hits) / n_sents, 3)
        sent_copy_rate = round((len(exact_hits) + len(near_hits)) / n_sents, 3)
        ngram_rate = ngram_copy_coverage(revised, original, n=6)
        effective_rate = max(sent_copy_rate, ngram_rate)

        orig_nums, rev_nums = extract_key_numbers(original), extract_key_numbers(revised)
        lost_num_keys = [k for k in orig_nums if k not in rev_nums]
        lost_numbers = [orig_nums[k] for k in lost_num_keys]
        lost_terms = [t.strip() for t in (keep_terms or []) if t.strip() and original.count(t.strip()) > 0 and revised.count(t.strip()) == 0]
        orig_name_counts = Counter(m.group(1) for m in NAME_CANDIDATE_RE.finditer(original) if m.group(1) not in NAME_STOPWORDS)
        suspected_lost_names = [n for n, c in orig_name_counts.most_common() if c >= 2 and revised.count(n) == 0 and n not in lost_terms]
        orig_dlg = round(sum(len(m) for m in re.findall(r"[“「『](.*?)[”」』]", original, re.S)) / max(orig_chars, 1), 3)
        fact_pairs = build_fact_review_pairs(
            orig_line_sents, rev_line_sents, original, revised,
            keep_terms=keep_terms, orig_nums=orig_nums, lost_num_keys=lost_num_keys,
            lost_terms=lost_terms, suspected_lost_names=suspected_lost_names, orig_name_counts=orig_name_counts,
        )

        overlap_band, display_verdict = _describe_overlap(effective_rate, task)
        report.update({
            "original_chars_excl_whitespace": orig_chars,
            "char_change_ratio": round((rev_chars - orig_chars) / max(orig_chars, 1), 3),
            "original_dialogue_ratio": orig_dlg,
            "dialogue_ratio_delta": round(dialogue_ratio - orig_dlg, 3),
            "verbatim_sentences": len(exact_hits),
            "verbatim_rate": verbatim_rate,
            "near_verbatim_sentences": len(near_hits),
            "near_verbatim_rate": near_rate,
            "ngram_copy_rate": ngram_rate,
            "effective_copy_rate": effective_rate,
            "overlap_band": overlap_band,
            "display_verdict": display_verdict,
            "verbatim_matches": [h["sentence"] for h in exact_hits],
            "near_verbatim_matches": near_hits,
            "longest_identical_span_chars": span_len,
            "longest_identical_span_snippet": span_text[:80],
            "lost_numbers": lost_numbers,
            "lost_terms": lost_terms,
            "suspected_lost_names": suspected_lost_names,
            "fact_review_pairs": fact_pairs,
            "verdict": (
                "near-copy: not a real revision" if effective_rate >= 0.5 else
                "light edit" if effective_rate >= 0.25 else
                "genuine rewrite" if effective_rate >= 0.05 else
                "thorough rewrite"
            ),
        })

    if style_ref:
        report["style_comparison"] = compare_style(report, style_ref, extra_ai_markers, ignore_ai_markers)
    if task:
        report["task"] = task
        report["task_guidance"] = build_task_guidance(report, task, "effective_copy_rate" in report)
    return report


def _natural_key(path: Path) -> list:
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", path.name)]


def _chapter_key(path: Path):
    m = CHAPTER_NUM_RE.search(path.stem)
    if not m:
        return None
    raw = m.group(1) or m.group(2)
    return _zh_to_int(raw) if raw else None


def collect_chapter_files(inputs: list) -> list:
    files = []
    for item in inputs:
        p = Path(item)
        if p.is_dir():
            files.extend(sorted([f for f in p.iterdir() if f.is_file() and f.suffix.lower() in (".txt", ".md")], key=_natural_key))
        elif p.is_file():
            files.append(p)
        else:
            raise FileNotFoundError(f"Input path not found: {item}")
    return files


def pair_original_file_detail(rev_path: Path, orig_dir: Path) -> tuple:
    exact = orig_dir / rev_path.name
    if exact.is_file():
        return exact, None
    for ext in (".txt", ".md"):
        cand = orig_dir / (rev_path.stem + ext)
        if cand.is_file():
            return cand, None
    ck = _chapter_key(rev_path)
    if ck is not None:
        matches = sorted(
            [f for f in orig_dir.iterdir() if f.is_file() and f.suffix.lower() in (".txt", ".md") and _chapter_key(f) == ck],
            key=_natural_key,
        )
        if len(matches) == 1:
            return matches[0], None
        if len(matches) > 1:
            names = "、".join(m.name for m in matches[:3])
            return None, f"未匹配到唯一原稿（同章号存在 {len(matches)} 个候选: {names}），未执行对照"
    return None, "未匹配到唯一原稿，未执行对照"


def pair_original_file(rev_path: Path, orig_dir: Path):
    return pair_original_file_detail(rev_path, orig_dir)[0]


def evaluate_gates(r: dict, has_original: bool, *, min_chars=None, max_verbatim_rate=None, max_ai_density=None, fail_on_blocking=False) -> list:
    fails = []
    if min_chars and r["chars_excl_whitespace"] < min_chars:
        fails.append(f"字数 {r['chars_excl_whitespace']} < --min-chars {min_chars}")
    if max_verbatim_rate is not None and has_original and r["effective_copy_rate"] > max_verbatim_rate:
        fails.append(f"综合相似率 {r['effective_copy_rate']:.1%} > --max-verbatim-rate {max_verbatim_rate:.1%}")
    if max_ai_density is not None and r["ai_marker_density_per_1k"] > max_ai_density:
        fails.append(f"AI腔密度 {r['ai_marker_density_per_1k']}/千字 > --max-ai-density {max_ai_density}")
    if fail_on_blocking and r["blocking_issues"]:
        fails.append(f"命中 {len(r['blocking_issues'])} 项硬退化阻断")
    return fails


def format_text_report(r: dict, has_original: bool) -> str:
    lines = []
    if r.get("task_guidance"):
        tg = r["task_guidance"]
        lines.append(f"任务视角 [{tg['label']}]: {tg['summary']}")
        for tip in tg["focus"]:
            lines.append(f"  > {tip}")
    lines.extend([
        f"字数（去空白）: {r['chars_excl_whitespace']}",
        f"句子数: {r['sentences']}  平均句长: {r['avg_sentence_chars']}字  句长突发性(CV): {r['sentence_len_cv']} (标准差 {r['sentence_len_std']}字)",
        f"对话占比: {r['dialogue_ratio']:.1%}",
    ])
    if has_original:
        lines.append(f"原文字数: {r['original_chars_excl_whitespace']}  篇幅变化: {r['char_change_ratio']:+.1%}  对话占比变化: {r['dialogue_ratio_delta']:+.1%}")
        lines.append(
            f"与原文逐句相同: {r['verbatim_sentences']}/{r['sentences']} = {r['verbatim_rate']:.1%}"
            f"  近抄/换标点: {r['near_verbatim_sentences']} ({r['near_verbatim_rate']:.1%})"
            f"  6-gram字面覆盖: {r['ngram_copy_rate']:.1%}"
            f"  综合相似率: {r['effective_copy_rate']:.1%}  → {r.get('display_verdict', r['verdict'])}"
        )
        snip = f"（「{r['longest_identical_span_snippet']}」)" if r.get("longest_identical_span_snippet") else ""
        lines.append(f"最长连续相同片段: {r['longest_identical_span_chars']}字 {snip}".rstrip())
        for m in r["near_verbatim_matches"][:5]:
            tag = "换标点" if m["kind"] == "punct_swap" else f"相似{m['similarity']:.0%}"
            lines.append(f"  - L{m['line']} [{tag}] {m['revised']}")
        if r["lost_numbers"]:
            lines.append("疑似丢失原稿数字: " + "、".join(r["lost_numbers"][:10]))
        if r["lost_terms"]:
            lines.append("缺失指定专名/术语: " + "、".join(r["lost_terms"]))
        if r["suspected_lost_names"]:
            lines.append("疑似丢失高频人名: " + "、".join(r["suspected_lost_names"][:8]))
        if r.get("fact_review_pairs"):
            lines.append(f"关键事实与变更并排复核 ({len(r['fact_review_pairs'])}，请人工核对谁对谁/否定词/因果):")
            for fp in r["fact_review_pairs"][:10]:
                rloc = f"改稿L{fp['rev_line']}" if fp["rev_line"] else "改稿待定位"
                rtxt = fp["revised"] if fp["revised"] else "（未找到可靠对应句，请回看上下文）"
                lines.append(f"  # [{fp['label']}] 原稿L{fp['orig_line']} ↔ {rloc} ({fp['detail']})")
                lines.append(f"      原稿: {fp['original']}")
                lines.append(f"      改稿: {rtxt}")
        lines.append("复核提醒: 字面重合与数字留存不能证明情节保真，仍需人工复核人物施受关系、否定词与因果。")
    lines.append(f"内部重复句: {len(r['duplicate_sentences'])}")
    for s in r["duplicate_sentences"][:5]:
        lines.append(f"  - {s[:60]}")
    if r["intro_body_duplicates"]:
        lines.append(f"导语/正文首节重复: {len(r['intro_body_duplicates'])}")
        for hit in r["intro_body_duplicates"][:5]:
            lines.append(f"  - L{hit['intro_line']}↔L{hit['body_line']} ({hit['similarity']:.0%}) {hit['intro_sentence']}")
    if r["emotion_tags"]:
        lines.append("情绪标签: " + "、".join(f"{w}×{c}" for w, c in r["emotion_tags"].items()))
    lines.append(
        f"「不是…而是…」: {r['not_but_pattern']}  否定排比: {r['negation_parade']}  "
        f"破折号: {r['em_dash_count']}  省略号: {r['ellipsis_count']}  "
        f"短段落(≤30字一句一段): {r['one_sentence_paragraphs']}/{r['paragraphs']} (最长连击 {r['max_short_para_streak']})"
    )
    if r["trailer_endings"]:
        lines.append("预告片式收尾: " + "、".join(f"{w}×{c}" for w, c in r["trailer_endings"].items()))
    if r["ai_markers"]:
        top = "、".join(f"{w}×{c}" for w, c in sorted(r["ai_markers"].items(), key=lambda x: -x[1]))
        lines.append(f"常见套话/表达命中 ({r['ai_marker_density_per_1k']}/千字): {top}")
    if r.get("review_hints"):
        lines.append(f"词表提示 ({len(r['review_hints'])}，仅提示位置供复核，不代表平台审核结论):")
        for h in r["review_hints"][:10]:
            lines.append(f"  ? L{h['line']} [{h['category']}] {h['term']} → {h['snippet']}")
    if r.get("style_comparison"):
        sc = r["style_comparison"]
        m = sc["metrics"]
        lines.append(
            f"风格参照对照: 句长 {m['avg_sentence_chars']['revised']}(Δ{m['avg_sentence_chars']['delta']:+.1f})  "
            f"突发性CV {m['sentence_len_cv']['revised']}(Δ{m['sentence_len_cv']['delta']:+.3f})  "
            f"对话 {m['dialogue_ratio']['revised']:.1%}(Δ{m['dialogue_ratio']['delta']:+.1%})  "
            f"套话密度 {m['ai_marker_density_per_1k']['revised']}(Δ{m['ai_marker_density_per_1k']['delta']:+.2f})"
        )
        for note in sc["notes"]:
            lines.append(f"  ~ {note}")
    if r["blocking_issues"]:
        lines.append(f"硬退化阻断项 ({len(r['blocking_issues'])}):")
        for b in r["blocking_issues"]:
            lines.append(f"  ! [{b['code']}] {'L' + str(b['line']) + ' ' if b['line'] else ''}{b['detail']}")
    if r["formatting_warnings"]:
        lines.append(f"版式节奏提示 ({len(r['formatting_warnings'])}):")
        for w in r["formatting_warnings"]:
            lines.append(f"  * [{w['code']}] {'L' + str(w['line']) + ' ' if w['line'] else ''}{w['detail']}")
    return "\n".join(lines)


def _sanitize_gate_code(msg: str) -> str:
    if "--min-chars" in msg:
        return "min_chars"
    if "--max-verbatim-rate" in msg:
        return "max_verbatim_rate"
    if "--max-ai-density" in msg:
        return "max_ai_density"
    if "硬退化阻断" in msg:
        return "blocking_issues"
    if "改稿为空" in msg:
        return "empty_revised"
    if "未匹配到唯一原稿" in msg:
        return "unpaired_original"
    if "原稿为空" in msg:
        return "empty_original"
    return "gate_failed"


def build_feedback_summary(items: list, wants_comparison: bool, task: str = "") -> str:
    """Export a zero-manuscript-leakage diagnostic summary containing only version, rule IDs, positions, and counts."""
    lines = [
        "[novel-revision-checker 脱敏反馈摘要]",
        f"version: {__version__}",
        "entry: cli",
        f"mode: {'paired' if wants_comparison else 'standalone'} | task: {task or 'unspecified'} | chapters: {len(items)}",
        f"passed: {sum(1 for x in items if not x['gate_failures'])}/{len(items)}",
    ]
    for idx, item in enumerate(items, 1):
        r = item["report"]
        has_cmp = "effective_copy_rate" in r
        eff = f"{r['effective_copy_rate']:.3f}" if has_cmp else "na"
        ng = f"{r['ngram_copy_rate']:.3f}" if has_cmp else "na"
        g_codes = ",".join(_sanitize_gate_code(f) for f in item["gate_failures"]) or "none"
        b_codes = ",".join(f"{b['code']}@L{b['line']}" for b in r["blocking_issues"][:12]) or "none"
        w_codes = ",".join(f"{w['code']}@L{w['line']}" for w in r["formatting_warnings"][:12]) or "none"
        i_locs = ",".join(f"L{h['intro_line']}<->L{h['body_line']}" for h in r["intro_body_duplicates"][:8]) or "none"
        fp_codes = ",".join(
            f"{fp['kind']}@L{fp['orig_line']}->{('L' + str(fp['rev_line'])) if fp['rev_line'] else 'unlocated'}"
            for fp in r.get("fact_review_pairs", [])[:12]
        ) or "none"
        hint_locs = ",".join(f"L{h['line']}" for h in r.get("review_hints", [])[:12]) or "none"
        lines.append(
            f"ch#{idx}: status={'PASS' if not item['gate_failures'] else 'FAIL'} gates=[{g_codes}] "
            f"chars={r['chars_excl_whitespace']} sents={r['sentences']} eff={eff} ngram={ng} "
            f"cv={r['sentence_len_cv']} dlg={r['dialogue_ratio']:.3f} marker_1k={r['ai_marker_density_per_1k']}"
        )
        lines.append(
            f"  rules: blocking=[{b_codes}] warnings=[{w_codes}] intro_dup=[{i_locs}] "
            f"fact_review=[{fp_codes}] lost_nums={len(r.get('lost_numbers', []))} "
            f"lost_entities={len(r.get('lost_terms', [])) + len(r.get('suspected_lost_names', []))} "
            f"wordlist_hits={len(r.get('review_hints', []))}({hint_locs})"
        )
    lines.append("privacy: 已去除文件名、路径、正文摘录、角色专名、具体数字与词表命中原词，预览确认后可复制。")
    return "\n".join(lines)


def _highlight_chapter_html(text: str, r: dict) -> str:
    exact_set = set(r.get("verbatim_matches", []))
    near_map = {m["revised"]: m for m in r.get("near_verbatim_matches", [])}
    intro_set = {h["body_sentence"] for h in r.get("intro_body_duplicates", [])} | {h["intro_sentence"] for h in r.get("intro_body_duplicates", [])}
    ai_words = sorted(r.get("ai_markers", {}).keys(), key=len, reverse=True)
    ai_re = re.compile("|".join(re.escape(w) for w in ai_words)) if ai_words else None

    def _mark_ai(raw_s: str) -> str:
        esc = html.escape(raw_s)
        return ai_re.sub(lambda m: f'<mark class="ai">{m.group(0)}</mark>', esc) if ai_re else esc

    out = []
    for ln, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        segs, pos = [], 0
        for m in SENT_END.finditer(line):
            segs.append(line[pos:m.end()])
            pos = m.end()
        if pos < len(line):
            segs.append(line[pos:])
        rendered = []
        for seg in segs:
            norm = normalize(seg)
            if norm in exact_set:
                rendered.append(f'<span class="hl-exact" title="与原文逐句完全相同">{html.escape(seg)}</span>')
            elif norm[:80] in near_map:
                nm = near_map[norm[:80]]
                tip = html.escape(f"{'换标点照搬' if nm['kind']=='punct_swap' else '高相似近抄'} ({nm['similarity']:.0%}) 原句: {nm['original']}")
                rendered.append(f'<span class="hl-near" title="{tip}">{html.escape(seg)}</span>')
            elif norm[:80] in intro_set:
                rendered.append(f'<span class="hl-intro" title="导语与正文首节重复">{html.escape(seg)}</span>')
            else:
                rendered.append(_mark_ai(seg))
        out.append(f'<p><span class="ln">L{ln}</span>{"".join(rendered)}</p>')
    return "\n".join(out)


def render_html_report(items: list) -> str:
    """Render standalone single-file HTML report with zero external CDN dependencies."""
    total_chars = sum(x["report"]["chars_excl_whitespace"] for x in items)
    failed_cnt = sum(1 for x in items if x["gate_failures"])
    rows, sections = [], []
    for idx, item in enumerate(items, 1):
        r, name = item["report"], item["name"]
        verdict = r.get("display_verdict", r.get("verdict", "单稿/未完成对照"))
        rate_txt = f"{r['effective_copy_rate']:.1%}" if "effective_copy_rate" in r else "-"
        badge = '<span class="ok">PASS</span>' if not item["gate_failures"] else '<span class="fail">FAIL</span>'
        rows.append(
            f'<tr><td><a href="#ch-{idx}">{html.escape(name)}</a></td><td>{r["chars_excl_whitespace"]}</td>'
            f'<td>{rate_txt}</td><td>{html.escape(verdict)}</td><td>{r["sentence_len_cv"]}</td>'
            f'<td>{r["ai_marker_density_per_1k"]}</td><td>{len(r["blocking_issues"])}</td><td>{badge}</td></tr>'
        )
        task_html = ""
        if r.get("task_guidance"):
            tg = r["task_guidance"]
            tips = "".join(f"<li>{html.escape(t)}</li>" for t in tg["focus"])
            task_html = f'<div class="task-box"><b>任务视角 · {html.escape(tg["label"])}</b>：{html.escape(tg["summary"])}<ul>{tips}</ul></div>'
        alerts = []
        for f in item["gate_failures"]:
            alerts.append(f'<li class="fail-li">门禁未过: {html.escape(f)}</li>')
        for b in r["blocking_issues"]:
            alerts.append(f'<li class="fail-li">[{html.escape(b["code"])}] L{b["line"]} {html.escape(b["detail"])}</li>')
        if r.get("lost_numbers"):
            alerts.append(f'<li>疑似丢失原稿数字: {html.escape("、".join(r["lost_numbers"]))}</li>')
        if r.get("lost_terms") or r.get("suspected_lost_names"):
            alerts.append(f'<li>疑似丢失专名/人名: {html.escape("、".join(r.get("lost_terms", []) + r.get("suspected_lost_names", [])))}</li>')
        for h in r.get("review_hints", [])[:15]:
            alerts.append(f'<li>词表提示 L{h["line"]} [{html.escape(h["category"])}] {html.escape(h["term"])}: {html.escape(h["snippet"])}</li>')
        alert_html = f'<ul class="alerts">{"".join(alerts)}</ul>' if alerts else '<p class="muted">无阻断或门禁异常。</p>'
        fact_html = ""
        if r.get("fact_review_pairs"):
            frows = []
            for fp in r["fact_review_pairs"]:
                rloc = f"L{fp['rev_line']}" if fp["rev_line"] else "待定位"
                rtxt = html.escape(fp["revised"]) if fp["revised"] else '<span class="muted">未找到可靠对应句，请回看上下文</span>'
                frows.append(
                    f'<tr><td><b>{html.escape(fp["label"])}</b><br><span class="muted">{html.escape(fp["detail"])}</span></td>'
                    f'<td><span class="ln">L{fp["orig_line"]}</span>{html.escape(fp["original"])}</td>'
                    f'<td><span class="ln">{rloc}</span>{rtxt}</td></tr>'
                )
            fact_html = (
                '<div class="fact-wrap"><h3>关键事实与变更并排复核（人物关系、否定词与因果请人工确认）</h3>'
                '<table><thead><tr><th>复核类型</th><th>原稿位置与句子</th><th>改稿对应位置与句子</th></tr></thead>'
                f'<tbody>{"".join(frows)}</tbody></table></div>'
            )
        sections.append(
            f'<section id="ch-{idx}" class="card"><h2>{html.escape(name)} {badge}</h2>{task_html}'
            f'<div class="meta">字数: <b>{r["chars_excl_whitespace"]}</b> | 句长: <b>{r["avg_sentence_chars"]}字</b> | '
            f'突发性CV: <b>{r["sentence_len_cv"]}</b> | 对话: <b>{r["dialogue_ratio"]:.1%}</b> | '
            f'综合相似率: <b>{rate_txt}</b> ({html.escape(verdict)}) | 常见套话密度: <b>{r["ai_marker_density_per_1k"]}/千字</b></div>'
            f'{alert_html}{fact_html}<div class="legend"><span class="hl-exact">逐句相同</span> '
            f'<span class="hl-near">换标点/高相似近抄</span> <span class="hl-intro">导语重复</span> '
            f'<mark class="ai">常见表达</mark></div>'
            f'<div class="prose">{_highlight_chapter_html(item["revised_text"], r)}</div></section>'
        )
    css = (
        "body{font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;max-width:980px;margin:24px auto;padding:0 16px;color:#1f2937;background:#f8fafc;line-height:1.75}"
        "h1{font-size:1.5rem;margin-bottom:4px}h3{font-size:1rem;margin:12px 0 6px}.muted{color:#64748b;font-size:.88rem}"
        "table{width:100%;border-collapse:collapse;background:#fff;margin:10px 0 14px;border-radius:8px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.06)}"
        "th,td{padding:8px 10px;border-bottom:1px solid #e2e8f0;text-align:left;font-size:.89rem;vertical-align:top}th{background:#f1f5f9}"
        ".card{background:#fff;border-radius:10px;padding:18px 20px;margin:18px 0;box-shadow:0 1px 4px rgba(0,0,0,.06)}"
        ".meta{background:#f8fafc;padding:10px 12px;border-radius:6px;font-size:.9rem;margin-bottom:10px}"
        ".task-box{background:#eff6ff;border:1px solid #bfdbfe;border-radius:8px;padding:10px 12px;margin-bottom:10px;font-size:.9rem}.task-box ul{margin:4px 0 0;padding-left:20px}"
        ".ok{background:#dcfce7;color:#166534;padding:2px 8px;border-radius:12px;font-size:.8rem;font-weight:600}"
        ".fail{background:#fee2e2;color:#991b1b;padding:2px 8px;border-radius:12px;font-size:.8rem;font-weight:600}"
        ".alerts{margin:8px 0 12px;padding-left:20px;font-size:.9rem}.fail-li{color:#b91c1c;font-weight:500}"
        ".legend{font-size:.82rem;margin:10px 0}.legend span,.legend mark{padding:2px 6px;border-radius:4px;margin-right:6px}"
        ".hl-exact{background:#fecaca;border-bottom:2px solid #dc2626}.hl-near{background:#fed7aa;border-bottom:2px solid #ea580c}"
        ".hl-intro{background:#e9d5ff;border-bottom:2px solid #9333ea}mark.ai{background:#fef08a;padding:0 2px;border-radius:3px}"
        ".prose p{margin:6px 0;font-size:.96rem}.ln{display:inline-block;min-width:38px;color:#94a3b8;font-size:.78rem;user-select:none;margin-right:4px}"
    )
    return (
        f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>novel-revision-checker 核查报告</title>'
        f'<style>{css}</style></head><body><h1>novel-revision-checker 改稿核查报告</h1>'
        f'<p class="muted">共核查 {len(items)} 章 · 总字数 {total_chars} · 达标 {len(items) - failed_cnt}/{len(items)} · v{__version__}（本地生成，本报告含正文摘录，公开反馈前请脱敏或改用 --feedback-summary）</p>'
        f'<table><thead><tr><th>章节</th><th>字数</th><th>综合相似率</th><th>判定</th><th>突发性CV</th><th>套话/千字</th><th>阻断</th><th>门禁</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>{"".join(sections)}</body></html>'
    )


def _configure_stdio() -> None:
    """Ensure UTF-8 output on Windows consoles (avoids cp1252 UnicodeEncodeError)."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if reconf:
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main(argv=None) -> int:
    _configure_stdio()
    ap = argparse.ArgumentParser(description="Chinese web-novel revision QA (zero dependencies)")
    ap.add_argument("revised", nargs="+", help="revised chapter file(s) or directory")
    ap.add_argument("--original", help="original chapter file (for single-chapter mode)")
    ap.add_argument("--original-dir", help="directory of original chapters paired by filename or chapter number")
    ap.add_argument("--task", choices=TASK_CHOICES, help="interpret results for proofread (校对), polish (润色), or rewrite (重写)")
    ap.add_argument("--style-ref", help="author-approved reference chapter for style comparison")
    ap.add_argument("--wordlist", help="custom review wordlist (.json or .txt)")
    ap.add_argument("--builtin-wordlist", action="store_true", help="enable bundled extensible platform review hint list")
    ap.add_argument("--config", help="path to .novel-check.toml config file")
    ap.add_argument("--no-config", action="store_true", help="ignore .novel-check.toml in current directory")
    ap.add_argument("--json", action="store_true", help="output JSON")
    ap.add_argument("--feedback-summary", action="store_true", help="output sanitized diagnostic summary without filenames or prose")
    ap.add_argument("--html", help="write standalone single-file HTML report to PATH")
    ap.add_argument("--min-chars", type=int, help="fail if below this character count")
    ap.add_argument("--max-verbatim-rate", type=float, help="fail if effective copy rate exceeds this (0-1)")
    ap.add_argument("--max-ai-density", type=float, help="fail if AI cliché density per 1k chars exceeds this")
    ap.add_argument("--near-threshold", type=float, help="similarity threshold (0-1) for near-verbatim sentences (default: 0.85)")
    ap.add_argument("--intro-threshold", type=float, help="similarity threshold (0-1) for intro vs body duplication (default: 0.85)")
    ap.add_argument("--intro-paragraphs", type=int, help="number of opening paragraphs treated as intro (0 = auto)")
    ap.add_argument("--keep-terms", help="comma-separated character names or terms to preserve from original")
    ap.add_argument("--fail-on-blocking", action="store_true", default=None, help="fail if any hard degeneration blocker is found")
    ap.add_argument("--version", action="version", version=f"novel-revision-checker {__version__}")
    args = ap.parse_args(argv)

    cfg = {}
    cfg_base = Path.cwd()
    if not args.no_config:
        cfg_path = Path(args.config) if args.config else Path(".novel-check.toml")
        if cfg_path.is_file():
            cfg = load_config(cfg_path)
            cfg_base = cfg_path.resolve().parent
        elif args.config:
            print(f"ERROR: config file not found: {cfg_path}", file=sys.stderr)
            return 2

    def _pick(cli_val, cfg_key, default=None):
        return cli_val if cli_val is not None else cfg.get(cfg_key, default)

    def _resolve_path(cli_val, cfg_key):
        val = _pick(cli_val, cfg_key)
        if not val:
            return None
        p = Path(val)
        if not p.is_absolute() and cli_val is None and not p.exists() and (cfg_base / p).exists():
            return cfg_base / p
        return p

    task = _pick(args.task, "task", "") or ""
    if task and task not in TASK_CHOICES:
        print(f"ERROR: unsupported task '{task}' (expected one of {', '.join(TASK_CHOICES)})", file=sys.stderr)
        return 2
    min_chars = _pick(args.min_chars, "min_chars")
    if task == "proofread" and args.max_verbatim_rate is None:
        max_verbatim_rate = None
    else:
        max_verbatim_rate = _pick(args.max_verbatim_rate, "max_verbatim_rate")
    max_ai_density = _pick(args.max_ai_density, "max_ai_density")
    near_threshold = float(_pick(args.near_threshold, "near_threshold", 0.85))
    intro_threshold = float(_pick(args.intro_threshold, "intro_threshold", 0.85))
    intro_paragraphs = int(_pick(args.intro_paragraphs, "intro_paragraphs", 0))
    fail_on_blocking = bool(_pick(args.fail_on_blocking, "fail_on_blocking", False))
    extra_ai = list(cfg.get("extra_ai_markers", []))
    ignore_ai = list(cfg.get("ignore_ai_markers", []))
    keep_terms = [t.strip() for t in args.keep_terms.split(",") if t.strip()] if args.keep_terms else list(cfg.get("keep_terms", []))

    wordlist = {}
    if args.builtin_wordlist or cfg.get("builtin_wordlist"):
        if not DEFAULT_WORDLIST.is_file():
            print("ERROR: 内置词表缺失，请检查安装包，或关闭内置词表并使用 --wordlist 指定文件。", file=sys.stderr)
            return 2
        wordlist.update(load_wordlist(DEFAULT_WORDLIST))
    wl_path = _resolve_path(args.wordlist, "wordlist")
    if wl_path:
        for cat, terms in load_wordlist(wl_path).items():
            wordlist.setdefault(cat, []).extend(terms)

    ref_path = _resolve_path(args.style_ref, "style_ref")
    style_ref_text = ""
    if ref_path:
        if not ref_path.is_file():
            print(f"ERROR: style reference file not found: {ref_path}", file=sys.stderr)
            return 2
        style_ref_text = read_text_auto(ref_path)
        if not style_ref_text.strip():
            print(f"ERROR: style reference file is empty: {ref_path}", file=sys.stderr)
            return 2

    files = collect_chapter_files(args.revised)
    if not files:
        print("ERROR: no .txt/.md chapter files found", file=sys.stderr)
        return 2
    is_batch = len(files) > 1 or any(Path(p).is_dir() for p in args.revised)
    orig_dir = Path(args.original_dir) if args.original_dir else None

    if args.original and (is_batch or orig_dir is not None):
        print("ERROR: --original 仅适用于单章，且不能与 --original-dir 同用。", file=sys.stderr)
        return 2
    if (orig_dir and not orig_dir.is_dir()) or (args.original and not Path(args.original).is_file()):
        print("ERROR: 请检查原稿文件或原稿目录路径。", file=sys.stderr)
        return 2
    wants_comparison = bool(args.original or orig_dir)
    if not wants_comparison and (args.max_verbatim_rate is not None or args.keep_terms):
        print("ERROR: 指定相似率上限或必保专名时须提供 --original 或 --original-dir。", file=sys.stderr)
        return 2
    if not wants_comparison and (max_verbatim_rate is not None or keep_terms) and not args.feedback_summary:
        print("提示: 单稿模式未执行配置中的原稿对照项。", file=sys.stderr)

    items = []
    for fpath in files:
        rev_text = read_text_auto(fpath)
        pair_err = None
        if args.original and not is_batch:
            orig_path = Path(args.original)
        elif orig_dir:
            orig_path, pair_err = pair_original_file_detail(fpath, orig_dir)
        else:
            orig_path = None
        orig_text = read_text_auto(orig_path) if orig_path else ""
        r = analyze(
            rev_text, orig_text,
            near_threshold=near_threshold, intro_threshold=intro_threshold, intro_paragraphs=intro_paragraphs,
            extra_ai_markers=extra_ai, ignore_ai_markers=ignore_ai, keep_terms=keep_terms,
            wordlist=wordlist or None, style_ref=style_ref_text, task=task,
        )
        fails = evaluate_gates(r, "effective_copy_rate" in r, min_chars=min_chars, max_verbatim_rate=max_verbatim_rate,
                               max_ai_density=max_ai_density, fail_on_blocking=fail_on_blocking)
        if not rev_text.strip():
            fails.append("改稿为空，未完成核查")
        if wants_comparison and orig_path is None:
            fails.append(pair_err or "未匹配到唯一原稿，未执行对照")
        elif orig_path and not orig_text.strip():
            fails.append("原稿为空，未执行对照")
        items.append({"name": fpath.name, "path": str(fpath), "original_path": str(orig_path) if orig_path else None,
                      "revised_text": rev_text, "report": r, "gate_failures": fails})

    if args.html:
        Path(args.html).write_text(render_html_report(items), encoding="utf-8")

    any_failed = any(x["gate_failures"] for x in items)
    if args.feedback_summary:
        print(build_feedback_summary(items, wants_comparison, task))
        return 1 if any_failed else 0

    if args.json:
        if not is_batch:
            print(json.dumps(items[0]["report"], ensure_ascii=False, indent=2))
        else:
            rates = [x["report"]["effective_copy_rate"] for x in items if "effective_copy_rate" in x["report"]]
            payload = {
                "summary": {
                    "chapters": len(items),
                    "total_chars": sum(x["report"]["chars_excl_whitespace"] for x in items),
                    "avg_effective_copy_rate": round(sum(rates) / len(rates), 3) if rates else None,
                    "passed": sum(1 for x in items if not x["gate_failures"]),
                    "failed": sum(1 for x in items if x["gate_failures"]),
                },
                "chapters": [{"file": x["name"], "original": x["original_path"], "passed": not x["gate_failures"],
                              "gate_failures": x["gate_failures"], "report": x["report"]} for x in items],
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif not is_batch:
        print(format_text_report(items[0]["report"], "effective_copy_rate" in items[0]["report"]))
    else:
        total_chars = sum(x["report"]["chars_excl_whitespace"] for x in items)
        rates = [x["report"]["effective_copy_rate"] for x in items if "effective_copy_rate" in x["report"]]
        for x in items:
            r = x["report"]
            status = "PASS" if not x["gate_failures"] else "FAIL"
            cp = f"相似 {r['effective_copy_rate']:.1%}({r.get('display_verdict', r['verdict'])})" if "effective_copy_rate" in r else ("未执行原稿对照" if wants_comparison else "无原稿对照")
            print(f"[{status}] {x['name']} | {r['chars_excl_whitespace']}字 | {cp} | CV {r['sentence_len_cv']} | "
                  f"套话 {r['ai_marker_density_per_1k']}/千字 | 导语重 {len(r['intro_body_duplicates'])} | 阻断 {len(r['blocking_issues'])}")
            for f in x["gate_failures"]:
                print(f"       -> {f}")
        avg_txt = f"  均值相似率: {sum(rates)/len(rates):.1%}" if rates else ""
        print(f"汇总: {len(items)}章  总字数: {total_chars}{avg_txt}  达标: {sum(1 for x in items if not x['gate_failures'])}/{len(items)}")

    if any_failed:
        for x in items:
            for f in x["gate_failures"]:
                print(f"FAIL [{x['name']}]: {f}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
