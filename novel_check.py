#!/usr/bin/env python3
"""Revision QA for Chinese web-novel chapters. Zero dependencies.

Checks a revised chapter against its original:
- character count (excluding whitespace)
- verbatim-identical sentence rate
- longest consecutive identical span (characters)
- duplicated sentences inside the revision
- AI-flavor marker word frequencies
- dialogue ratio and average sentence length
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

SENT_END = re.compile(r"(?:[。！？!?…]+|\.{3,})[”’」』\"'）】》]*")
PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)
AI_MARKERS = ["死死", "猛地", "严严实实", "不禁", "缓缓", "微微", "淡淡",
              "仿佛", "宛如", "瞬间", "顿时", "心中一震", "嘴角勾起",
              "眼中闪过", "深吸一口气", "空气仿佛凝固", "瞳孔骤缩",
              "嘴角勾起一抹", "心中掀起惊涛骇浪", "心头一沉", "众人震惊",
              "倒吸一口凉气", "全场鸦雀无声", "不由自主", "情不自禁"]
EMOTION_TAGS = ["怒道", "悲痛欲绝", "娇嗔", "冷冷地说道", "淡淡地说道",
                "愤怒地说道", "激动地说道"]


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
    counts = Counter(m.group(0) for m in pat.finditer(text))
    return dict(counts)


def longest_common_span_detail(a: str, b: str) -> tuple:
    """Longest common substring (length, snippet) via suffix automaton over the shorter string."""
    if not a or not b:
        return 0, ""
    if len(a) > len(b):
        a, b = b, a
    # Build SAM for a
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


def analyze(revised: str, original: str = "") -> dict:
    rev_norm = normalize(revised)
    rev_sents = sentences(revised)
    report = {
        "chars_excl_whitespace": len(rev_norm),
        "sentences": len(rev_sents),
        "avg_sentence_chars": round(len(rev_norm) / max(len(rev_sents), 1), 1),
        "dialogue_ratio": round(
            sum(len(m) for m in re.findall(r"[“「『](.*?)[”」』]", revised, re.S))
            / max(len(rev_norm), 1), 3),
        "duplicate_sentences": [s for s, c in Counter(rev_sents).items() if c > 1],
        "ai_markers": count_non_overlapping(revised, AI_MARKERS),
        "emotion_tags": count_non_overlapping(revised, EMOTION_TAGS),
        "not_but_pattern": len(re.findall(r"不是[^。！？]{0,30}而是", revised)),
        "ellipsis_count": revised.count("……") + revised.count("..."),
        "one_sentence_paragraphs": sum(
            1 for para in revised.split("\n") if para.strip()
            and len(sentences(para)) == 1 and len(normalize(para)) <= 30),
        "paragraphs": sum(1 for para in revised.split("\n") if para.strip()),
    }
    if original:
        orig_sents = set(sentences(original))
        identical = [s for s in rev_sents if s in orig_sents]
        span_len, span_text = longest_common_span_detail(rev_norm, normalize(original))
        report["original_chars_excl_whitespace"] = len(normalize(original))
        report["verbatim_sentences"] = len(identical)
        report["verbatim_rate"] = round(len(identical) / max(len(rev_sents), 1), 3)
        report["longest_identical_span_chars"] = span_len
        report["longest_identical_span_snippet"] = span_text[:80]
        rate = report["verbatim_rate"]
        report["verdict"] = (
            "near-copy: not a real revision" if rate >= 0.5 else
            "light edit" if rate >= 0.25 else
            "genuine rewrite" if rate >= 0.05 else
            "thorough rewrite")
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Chinese web-novel revision QA")
    ap.add_argument("revised", help="revised chapter file (.txt/.md)")
    ap.add_argument("--original", help="original chapter file to compare against")
    ap.add_argument("--json", action="store_true", help="output JSON")
    ap.add_argument("--min-chars", type=int, help="fail if below this character count")
    ap.add_argument("--max-verbatim-rate", type=float,
                    help="fail if verbatim sentence rate exceeds this (0-1)")
    args = ap.parse_args(argv)

    revised = read_text_auto(Path(args.revised))
    original = read_text_auto(Path(args.original)) if args.original else ""
    r = analyze(revised, original)

    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"字数（去空白）: {r['chars_excl_whitespace']}")
        print(f"句子数: {r['sentences']}  平均句长: {r['avg_sentence_chars']}字")
        print(f"对话占比: {r['dialogue_ratio']:.1%}")
        if original:
            print(f"原文 字数: {r['original_chars_excl_whitespace']}")
            print(f"与原文逐句相同: {r['verbatim_sentences']}/{r['sentences']}"
                  f" = {r['verbatim_rate']:.1%}  → {r['verdict']}")
            print(f"最长连续相同片段: {r['longest_identical_span_chars']}字")
        print(f"内部重复句: {len(r['duplicate_sentences'])}")
        for s in r["duplicate_sentences"][:5]:
            print(f"  - {s[:60]}")
        if r["emotion_tags"]:
            print("情绪标签: " + "、".join(
                f"{w}×{c}" for w, c in r["emotion_tags"].items()))
        print(f"「不是…而是…」句式: {r['not_but_pattern']}  省略号: {r['ellipsis_count']}"
              f"  短段落(≤30字一句一段): {r['one_sentence_paragraphs']}/{r['paragraphs']}")
        if r["ai_markers"]:
            print("AI腔高频词: " + "、".join(
                f"{w}×{c}" for w, c in sorted(
                    r["ai_markers"].items(), key=lambda x: -x[1])))

    if args.min_chars and r["chars_excl_whitespace"] < args.min_chars:
        print(f"FAIL: below --min-chars {args.min_chars}", file=sys.stderr)
        return 1
    if (args.max_verbatim_rate is not None and original
            and r["verbatim_rate"] > args.max_verbatim_rate):
        print(f"FAIL: verbatim rate above {args.max_verbatim_rate}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
