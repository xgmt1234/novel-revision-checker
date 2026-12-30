#!/usr/bin/env python3
"""Revision QA for Chinese web-novel chapters. Zero third-party dependencies.

Two-sided revision contract & chapter health check:
- Left gate (anti-fake-revision): exact & punctuation-stripped verbatim rate,
  fuzzy near-verbatim rate, longest consecutive span (with snippet), intro/body
  duplication, internal duplicate sentences.
- Right gate (anti-drift / anti-retcon): key number retention, character/term
  retention, character-count & dialogue-ratio drift.
- Delivery health: hard degeneration blockers (AI chat residue, Markdown leaks,
  meta-discourse leaks, unmatched quotes, abrupt truncation), brick-wall
  paragraphs, choppy short-paragraph streaks, sentence-length burstiness (CV),
  non-overlapping AI cliché density, emotion tags, and formulaic patterns.
"""
import argparse
import difflib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

SENT_END = re.compile(r"(?:[。！？!?…]+|\.{3,})[”’」』\"'）】》]*")
PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)
INTRO_MARK_RE = re.compile(r"^(?:【?\s*(?:导语|简介|引子|楔子)\s*】?[:：]?)\s*$")
BODY_MARK_RE = re.compile(r"^(?:【?\s*正文\s*】?[:：]?|第[零一二三四五六七八九十百千万\d]+[章节回].*|[-—=*]{3,})\s*$")

AI_MARKERS = [
    "死死", "猛地", "严严实实", "不禁", "缓缓", "微微", "淡淡",
    "仿佛", "宛如", "瞬间", "顿时", "心中一震", "嘴角勾起",
    "眼中闪过", "深吸一口气", "空气仿佛凝固", "瞳孔骤缩",
    "嘴角勾起一抹", "心中掀起惊涛骇浪", "心头一沉", "众人震惊",
    "倒吸一口凉气", "全场鸦雀无声", "不由自主", "情不自禁",
]
EMOTION_TAGS = [
    "怒道", "悲痛欲绝", "娇嗔", "冷冷地说道", "淡淡地说道",
    "愤怒地说道", "激动地说道",
]
TRAILER_ENDINGS = [
    "才刚刚开始", "没人知道", "一切都变了", "命运的齿轮",
    "真正的较量", "风暴才刚刚", "属于他的时代", "属于她的时代",
]
CHAT_RESIDUE_RE = re.compile(
    r"(?:好的[，,。!！]|以下是(?:改写|修改|润色)|改写如下|修改说明[:：]|"
    r"润色后的?正文|作为一个?AI|如果你需要|我可以帮你|\[待补充\]|\[此处[^\]]{0,15}\]|\bTODO\b|\bTBD\b)"
)
META_DISCOURSE_RE = re.compile(
    r"(?:前文提到|上一?章(?:提到|所述|中)|本章主要|此处埋下伏笔|伏笔待回收|后续剧情将|（注[:：]|\(注[:：])"
)
NUMBER_TOKEN_RE = re.compile(
    r"第[零一二两三四五六七八九十百千万\d]+[章回卷层重阶境级排号楼名次天年]"
    r"|\d+(?:\.\d+)?[万千百亿]+(?:年|月|日|天|岁|两|钱|文|元|块|层|重|阶|境|级|品|米|里|丈|斤|人|名|个|次|倍|成|号|楼)?"
    r"|\d+(?:\.\d+)?(?:%|年|月|日|天|岁|时|刻|两|钱|文|元|块|层|重|阶|境|级|品|米|里|丈|寸|斤|人|名|个|次|倍|成|号|楼)"
    r"|\d{2,}"
    r"|[零一二两三四五六七八九十百千万亿]+?(?:两|年|月|日|天|岁|元|块|层|重|阶|境|级|品|米|里|丈|斤|倍|成)"
)
NAME_CANDIDATE_RE = re.compile(
    r"(?:^|[，。！？：；“”「」『』\s])([\u4e00-\u9fff]{2,3})(?=说道|冷笑|低声|问道|笑道|叹道|沉默|转身|抬头|皱眉|盯着|看着|点头|摇头|开口|哼道|喊道|喝道)"
)
NAME_STOPWORDS = {
    "他们", "她们", "我们", "你们", "自己", "众人", "大家", "对方", "来人",
    "男人", "女人", "少年", "少女", "老人", "青年", "中年", "掌柜", "小二",
    "先生", "小姐", "大人", "公子", "姑娘", "心中", "眼中", "嘴角", "眉头",
    "声音", "目光", "眼神", "突然", "忽然", "缓缓", "微微", "淡淡", "死死",
    "猛地", "连忙", "随即", "立刻", "顿时", "不禁", "不由", "随后", "只见",
    "此时", "此刻", "这时", "那人", "此人", "有人", "无人", "所有人", "旁人",
}
ZH_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
ZH_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000, "亿": 100000000}


def read_text_auto(path: Path) -> str:
    """Read text supporting UTF-8/UTF-8-BOM, UTF-16, and GB18030/GBK (common in Windows editors)."""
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
    link = [-1]
    length = [0]
    nexts = [{}]
    last = 0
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
    best = run = best_end = 0
    state = 0
    for idx, ch in enumerate(b):
        if ch in nexts[state]:
            state = nexts[state][ch]
            run += 1
        else:
            while state != -1 and ch not in nexts[state]:
                state = link[state]
            if state == -1:
                state = 0
                run = 0
                continue
            run = length[state] + 1
            state = nexts[state][ch]
        if run > best:
            best = run
            best_end = idx + 1
    return best, b[best_end - best:best_end]


def longest_common_span(a: str, b: str) -> int:
    """Longest common substring length via suffix automaton over the shorter string."""
    return longest_common_span_detail(a, b)[0]


def _bigrams(s: str) -> set:
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) >= 2 else {s}


def sentence_similarity(skel_a: str, skel_b: str, bg_a: set, bg_b: set, threshold: float) -> float:
    """Fast similarity on punctuation-stripped sentences using length & bigram prefilter."""
    if not skel_a or not skel_b:
        return 0.0
    if skel_a == skel_b:
        return 1.0
    la, lb = len(skel_a), len(skel_b)
    if min(la, lb) / max(la, lb) < max(0.0, threshold - 0.15):
        return 0.0
    if bg_a and bg_b:
        overlap = len(bg_a & bg_b)
        if (2 * overlap) / (len(bg_a) + len(bg_b)) < max(0.0, threshold - 0.25):
            return 0.0
    return difflib.SequenceMatcher(None, skel_a, skel_b).ratio()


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
        num = float(body)
        if mag in ZH_UNITS:
            num *= ZH_UNITS[mag]
        val_str = str(int(num)) if num.is_integer() else f"{num:g}"
        return f"{prefix}{val_str}{suffix}"
    val = _zh_to_int(body + mag)
    return f"{prefix}{val}{suffix}" if val is not None else tok


def extract_key_numbers(text: str) -> dict:
    """Return mapping {canonical_number: first_surface_token} for meaningful numbers."""
    found = {}
    for m in NUMBER_TOKEN_RE.finditer(text):
        tok = m.group(0)
        if len(tok) == 2 and tok[0] in ("一", "两") and tok[1] in ("天", "年", "次", "个", "人", "声", "瞬", "刻"):
            continue
        key = _canonical_num(tok)
        found.setdefault(key, tok)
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
        saw_intro_mark = False
        for idx, (_, content) in enumerate(paras):
            if INTRO_MARK_RE.match(content):
                saw_intro_mark = True
                continue
            if idx > 0 and BODY_MARK_RE.match(content):
                split_idx = idx
                break
        if split_idx is None and saw_intro_mark:
            split_idx = min(2, len(paras) - 1)
        elif split_idx is None and len(paras) >= 4:
            split_idx = 2
    if split_idx is None:
        return []

    intro_part = [p for p in paras[:split_idx] if not INTRO_MARK_RE.match(p[1])]
    body_part = [p for p in paras[split_idx:split_idx + 20] if not BODY_MARK_RE.match(p[1])]
    intro_sents = []
    for ln, content in intro_part:
        for _, s in split_sentences_with_lines(content, min_len=6):
            sk = strip_punct(s)
            if len(sk) >= 6:
                intro_sents.append((ln, s, sk, _bigrams(sk)))
    body_sents = []
    for ln, content in body_part:
        for _, s in split_sentences_with_lines(content, min_len=6):
            sk = strip_punct(s)
            if len(sk) >= 6:
                body_sents.append((ln, s, sk, _bigrams(sk)))

    hits = []
    for iln, isent, isk, ibg in intro_sents:
        best = None
        for bln, bsent, bsk, bbg in body_sents:
            sim = sentence_similarity(isk, bsk, ibg, bbg, threshold)
            if sim >= threshold and (best is None or sim > best[0]):
                best = (sim, bln, bsent)
        if best:
            hits.append({
                "intro_line": iln,
                "body_line": best[1],
                "similarity": round(best[0], 3),
                "intro_sentence": isent[:80],
                "body_sentence": best[2][:80],
            })
    return hits


def check_hard_degeneration(text: str) -> tuple:
    """Detect delivery-blocking accidents and formatting warnings."""
    blockers = []
    warnings = []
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
            blockers.append({
                "code": "unmatched_pair",
                "line": 0,
                "detail": f"成对标点 {left}{right} 不成对（左{lc} / 右{rc}）",
            })

    non_empty = [(ln, raw.strip()) for ln, raw in enumerate(lines, 1) if raw.strip()]
    if non_empty and len(normalize(text)) >= 50:
        last_ln, last_line = non_empty[-1]
        if last_line[-1] not in "。！？!?…”’」』\"'）】》~—.":
            blockers.append({
                "code": "abrupt_truncation",
                "line": last_ln,
                "detail": f"章末疑似半截断章（未以标点收尾）: ...{last_line[-24:]}",
            })

    max_streak = cur_streak = 0
    for _, content in non_empty:
        if len(sentences(content)) == 1 and len(normalize(content)) <= 30:
            cur_streak += 1
            max_streak = max(max_streak, cur_streak)
        else:
            cur_streak = 0
    if max_streak >= 5:
        warnings.append({
            "code": "short_para_streak",
            "line": 0,
            "detail": f"连续 {max_streak} 段一句一段短碎段（电报体节奏偏强）",
        })
    return blockers, warnings, max_streak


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
) -> dict:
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
    one_sent_paras = sum(
        1 for para in paras_non_empty
        if len(sentences(para)) == 1 and len(normalize(para)) <= 30
    )
    dialogue_ratio = round(
        sum(len(m) for m in re.findall(r"[“「『](.*?)[”」』]", revised, re.S))
        / max(rev_chars, 1), 3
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

    if original:
        orig_norm = normalize(original)
        orig_chars = len(orig_norm)
        orig_sents_list = sentences(original)
        orig_sent_set = set(orig_sents_list)
        orig_skels = []
        orig_skel_map = {}
        for osent in orig_sents_list:
            sk = strip_punct(osent)
            if len(sk) >= 4:
                orig_skel_map.setdefault(sk, osent)
                orig_skels.append((osent, sk, _bigrams(sk)))

        exact_hits = []
        near_hits = []
        for ln, rsent in rev_line_sents:
            if rsent in orig_sent_set:
                exact_hits.append({"line": ln, "sentence": rsent})
                continue
            rsk = strip_punct(rsent)
            if len(rsk) >= 4 and rsk in orig_skel_map:
                near_hits.append({
                    "line": ln,
                    "kind": "punct_swap",
                    "similarity": 1.0,
                    "revised": rsent[:80],
                    "original": orig_skel_map[rsk][:80],
                })
                continue
            if len(rsk) >= 6:
                rbg = _bigrams(rsk)
                best_sim = 0.0
                best_orig = ""
                for osent, osk, obg in orig_skels:
                    sim = sentence_similarity(rsk, osk, rbg, obg, near_threshold)
                    if sim >= near_threshold and sim > best_sim:
                        best_sim = sim
                        best_orig = osent
                if best_sim >= near_threshold:
                    near_hits.append({
                        "line": ln,
                        "kind": "near_copy",
                        "similarity": round(best_sim, 3),
                        "revised": rsent[:80],
                        "original": best_orig[:80],
                    })

        span_len, span_text = longest_common_span_detail(rev_norm, orig_norm)
        n_sents = max(len(rev_sents), 1)
        verbatim_rate = round(len(exact_hits) / n_sents, 3)
        near_rate = round(len(near_hits) / n_sents, 3)
        effective_rate = round((len(exact_hits) + len(near_hits)) / n_sents, 3)

        orig_nums = extract_key_numbers(original)
        rev_nums = extract_key_numbers(revised)
        lost_numbers = [orig_nums[k] for k in orig_nums if k not in rev_nums]

        lost_terms = []
        for term in (keep_terms or []):
            t = term.strip()
            if t and original.count(t) > 0 and revised.count(t) == 0:
                lost_terms.append(t)

        orig_name_counts = Counter(
            m.group(1) for m in NAME_CANDIDATE_RE.finditer(original)
            if m.group(1) not in NAME_STOPWORDS
        )
        suspected_lost_names = [
            name for name, cnt in orig_name_counts.most_common()
            if cnt >= 2 and revised.count(name) == 0 and name not in lost_terms
        ]

        orig_dlg = round(
            sum(len(m) for m in re.findall(r"[“「『](.*?)[”」』]", original, re.S))
            / max(orig_chars, 1), 3
        )
        report.update({
            "original_chars_excl_whitespace": orig_chars,
            "char_change_ratio": round((rev_chars - orig_chars) / max(orig_chars, 1), 3),
            "original_dialogue_ratio": orig_dlg,
            "dialogue_ratio_delta": round(dialogue_ratio - orig_dlg, 3),
            "verbatim_sentences": len(exact_hits),
            "verbatim_rate": verbatim_rate,
            "near_verbatim_sentences": len(near_hits),
            "near_verbatim_rate": near_rate,
            "effective_copy_rate": effective_rate,
            "near_verbatim_matches": near_hits,
            "longest_identical_span_chars": span_len,
            "longest_identical_span_snippet": span_text[:80],
            "lost_numbers": lost_numbers,
            "lost_terms": lost_terms,
            "suspected_lost_names": suspected_lost_names,
            "verdict": (
                "near-copy: not a real revision" if effective_rate >= 0.5 else
                "light edit" if effective_rate >= 0.25 else
                "genuine rewrite" if effective_rate >= 0.05 else
                "thorough rewrite"
            ),
        })
    return report


def format_text_report(r: dict, has_original: bool) -> str:
    lines = [
        f"字数（去空白）: {r['chars_excl_whitespace']}",
        f"句子数: {r['sentences']}  平均句长: {r['avg_sentence_chars']}字  "
        f"句长突发性(CV): {r['sentence_len_cv']} (标准差 {r['sentence_len_std']}字)",
        f"对话占比: {r['dialogue_ratio']:.1%}",
    ]
    if has_original:
        lines.append(
            f"原文字数: {r['original_chars_excl_whitespace']}  "
            f"篇幅变化: {r['char_change_ratio']:+.1%}  "
            f"对话占比变化: {r['dialogue_ratio_delta']:+.1%}"
        )
        lines.append(
            f"与原文逐句相同: {r['verbatim_sentences']}/{r['sentences']} = {r['verbatim_rate']:.1%}"
            f"  近抄/换标点: {r['near_verbatim_sentences']} ({r['near_verbatim_rate']:.1%})"
            f"  综合相似率: {r['effective_copy_rate']:.1%}  → {r['verdict']}"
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
    lines.append(f"内部重复句: {len(r['duplicate_sentences'])}")
    for s in r["duplicate_sentences"][:5]:
        lines.append(f"  - {s[:60]}")
    if r["intro_body_duplicates"]:
        lines.append(f"导语/正文首节重复: {len(r['intro_body_duplicates'])}")
        for hit in r["intro_body_duplicates"][:5]:
            lines.append(
                f"  - L{hit['intro_line']}↔L{hit['body_line']} ({hit['similarity']:.0%}) {hit['intro_sentence']}"
            )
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
        lines.append(f"AI腔高频词 ({r['ai_marker_density_per_1k']}/千字): {top}")
    if r["blocking_issues"]:
        lines.append(f"硬退化阻断项 ({len(r['blocking_issues'])}):")
        for b in r["blocking_issues"]:
            loc = f"L{b['line']} " if b["line"] else ""
            lines.append(f"  ! [{b['code']}] {loc}{b['detail']}")
    if r["formatting_warnings"]:
        lines.append(f"版式节奏提示 ({len(r['formatting_warnings'])}):")
        for w in r["formatting_warnings"]:
            loc = f"L{w['line']} " if w["line"] else ""
            lines.append(f"  * [{w['code']}] {loc}{w['detail']}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Chinese web-novel revision QA")
    ap.add_argument("revised", help="revised chapter file (.txt/.md)")
    ap.add_argument("--original", help="original chapter file to compare against")
    ap.add_argument("--json", action="store_true", help="output JSON")
    ap.add_argument("--min-chars", type=int, help="fail if below this character count")
    ap.add_argument("--max-verbatim-rate", type=float,
                    help="fail if effective copy rate (exact + near-verbatim) exceeds this (0-1)")
    ap.add_argument("--near-threshold", type=float, default=0.85,
                    help="similarity threshold (0-1) for near-verbatim sentences (default: 0.85)")
    ap.add_argument("--intro-threshold", type=float, default=0.85,
                    help="similarity threshold (0-1) for intro vs body duplication (default: 0.85)")
    ap.add_argument("--intro-paragraphs", type=int, default=0,
                    help="number of opening paragraphs treated as intro (0 = auto)")
    ap.add_argument("--keep-terms", help="comma-separated character names or terms to preserve from original")
    ap.add_argument("--fail-on-blocking", action="store_true",
                    help="fail if any hard degeneration blocker is found")
    args = ap.parse_args(argv)

    revised = read_text_auto(Path(args.revised))
    original = read_text_auto(Path(args.original)) if args.original else ""
    keep_terms = [t.strip() for t in args.keep_terms.split(",") if t.strip()] if args.keep_terms else []
    r = analyze(
        revised,
        original,
        near_threshold=args.near_threshold,
        intro_threshold=args.intro_threshold,
        intro_paragraphs=args.intro_paragraphs,
        keep_terms=keep_terms,
    )

    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(format_text_report(r, bool(original)))

    failed = False
    if args.min_chars and r["chars_excl_whitespace"] < args.min_chars:
        print(f"FAIL: below --min-chars {args.min_chars}", file=sys.stderr)
        failed = True
    if args.max_verbatim_rate is not None and original and r["effective_copy_rate"] > args.max_verbatim_rate:
        print(f"FAIL: effective copy rate {r['effective_copy_rate']} above {args.max_verbatim_rate}", file=sys.stderr)
        failed = True
    if args.fail_on_blocking and r["blocking_issues"]:
        print(f"FAIL: {len(r['blocking_issues'])} blocking degeneration issue(s) found", file=sys.stderr)
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
