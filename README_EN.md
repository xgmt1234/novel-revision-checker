# novel-revision-checker

[![CI](https://github.com/xgmt1234/novel-revision-checker/actions/workflows/ci.yml/badge.svg)](https://github.com/xgmt1234/novel-revision-checker/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-green.svg)](https://www.python.org/)

[中文文档 (README.md)](README.md) · [Writing Workflow (ZH)](docs/writing-workflow.md) · [Offline Browser Tool](docs/index.html) · [Changelog](CHANGELOG.md)

**Zero-dependency, deterministic revision QA gate and open Agent Skill for LLM-assisted Chinese long-form fiction.**

Runs strictly on the Python 3.9+ standard library. No third-party packages, no network calls, and your manuscript never leaves your machine.

---

## Why This Exists

When authors use LLMs to revise serialized Chinese web-novel chapters, two failure modes happen constantly:

1. **Fake revisions (near-copy cheating)**: The model swaps commas for semicolons, splits/merges sentences, copies the lead teaser into Section 1, and hands back virtually the same prose.
2. **Canon drift (over-rewriting)**: The model aggressively rewrites to look "different" and silently drops critical numbers (`1998`, `30,000 taels`, `Floor 7`), renames or erases recurring characters, collapses dialogue into summary narration, or leaks chat wrappers (`Sure, here is the revised chapter:`) and Markdown syntax (`**bold**`) into publishable prose.

`novel-revision-checker` acts as an objective, millisecond-fast **two-sided deterministic gate** — verifiable by humans, CI pipelines, and coding/writing agents alike.

---

## Key Capabilities

- **Left Gate (Anti-Near-Copy)**:
  - Exact sentence match rate (`verbatim_rate`)
  - Punctuation-stripped & fuzzy near-copy detection (`near_verbatim_rate`, default threshold `0.85`)
  - **6-gram punctuation-stripped copy coverage (`ngram_copy_rate`)** — catches sentence-splitting/merging patchwriting that fools sentence-only comparators
  - Suffix-automaton longest consecutive identical span (with verbatim snippet)
  - Intro/lead vs. body Section 1 duplication detection
  - Internal duplicate sentence detection
- **Right Gate (Fidelity Preservation / Anti-Retcon)**:
  - Key number retention with Chinese↔Arabic equivalence (e.g., `三万两` ↔ `3万两`)
  - Explicit `--keep-terms` retention + auto-extracted high-frequency character name loss alerts
  - Length delta and dialogue-ratio drift reporting
- **Hard Degeneration Blockers (`--fail-on-blocking`)**:
  - AI assistant chat/draft residue, Markdown `**bold**`/`###` leakage, outline meta-discourse leakage, unmatched CJK quotation/bracket pairs, and abrupt end-of-chapter truncation
- **Rhythm, Style & Platform Health**:
  - Sentence-length **burstiness (CV = std / mean)** and length buckets
  - Non-overlapping longest-match AI cliché frequency & per-1k-char density
  - Author style-reference delta comparison (`--style-ref`)
  - Brick-wall paragraph (`>300 chars`) & telegraphic short-paragraph streak warnings
  - Extensible, neutral platform review hint wordlists (`--builtin-wordlist`, `--wordlist`)
- **Workflow & Distribution Surfaces**:
  - Multi-chapter batch directory mode with automatic filename / chapter-number pairing (`--original-dir`)
  - Standalone zero-CDN HTML diff report (`--html report.html`)
  - Cross-version `.novel-check.toml` config (`tomllib` on Python 3.11+, zero-dep fallback on 3.9–3.10)
  - Automatic Windows encoding detection (`UTF-8`, `UTF-8-BOM`, `GB18030/GBK`, `UTF-16`)
  - Open Agent Skill (`SKILL.md` + `agents/openai.yaml`) for Codex CLI, Claude Code, Cursor, and Antigravity
  - 100% client-side offline browser checker (`docs/index.html`) for non-technical authors

---

## Quick Start

### CLI (Python 3.9+, zero dependencies)

```bash
# Compare a revised chapter against its original + author style reference + HTML report
python3 novel_check.py examples/ch01_fake_revision.txt \
  --original examples/ch01_original.txt \
  --style-ref examples/style_reference.txt \
  --keep-terms "陈屿,周伯" \
  --builtin-wordlist \
  --html report.html

# Enforce delivery gates (non-zero exit code on violation)
python3 novel_check.py examples/ch01_good_revision.txt \
  --original examples/ch01_original.txt \
  --min-chars 400 --max-verbatim-rate 0.2 --fail-on-blocking

# Batch-check a chapter directory paired by filename or chapter number
python3 novel_check.py ./revised_chapters/ --original-dir ./original_chapters/ \
  --min-chars 2100 --max-verbatim-rate 0.25 --fail-on-blocking --json
```

### Verified Example Benchmark (`examples/`)

| Sample vs. `ch01_original.txt` | Exact Rate | 6-gram Coverage | Effective Copy Rate | Verdict | Lost Numbers / Terms | Blockers | Gate (`--max-verbatim-rate 0.2 --fail-on-blocking`) |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: | :---: |
| `ch01_fake_revision.txt` | 11.8% | **51.1%** | **51.1%** | `near-copy` | 4 nums, `周伯` | **3** | **FAIL (exit 1)** |
| `ch01_good_revision.txt` | 0.0% | **2.1%** | **2.1%** | `thorough rewrite` | **0** | **0** | **PASS (exit 0)** |

### Install as an Open Agent Skill

```bash
npx skills add xgmt1234/novel-revision-checker
```

Or install locally as a CLI package:

```bash
pip install --no-deps -e .
novel-check --version
```

---

## Testing

```bash
python3 -m unittest discover -s tests -v
python3 tests/test_novel_check.py
```

## License

MIT
