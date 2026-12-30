# novel-revision-checker

[![CI](https://github.com/xgmt1234/novel-revision-checker/actions/workflows/ci.yml/badge.svg)](https://github.com/xgmt1234/novel-revision-checker/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-green.svg)](https://www.python.org/)

[中文文档 (README.md)](README.md) · [**Try Online (GitHub Pages)**](https://xgmt1234.github.io/novel-revision-checker/) · [**Download Offline Single-Page HTML**](https://raw.githubusercontent.com/xgmt1234/novel-revision-checker/main/docs/index.html) ([source](docs/index.html)) · [Writing Workflow (ZH)](docs/writing-workflow.md) · [Changelog](CHANGELOG.md)

> Put your original draft and revised draft side by side to see which paragraphs barely moved and which years, amounts, or character names may have been dropped. Try the built-in samples online, or download the single-file tool to check offline.

**Zero-dependency, deterministic revision QA gate and open Agent Skill for Chinese long-form fiction.**

Runs strictly on the Python 3.9+ standard library (CLI) and vanilla JavaScript (single-page browser checker).

---

## Key Capabilities (`v0.6.0`)

- **Task-Oriented Interpretation (`--task proofread|polish|rewrite`)**:
  - Unspecified mode reports neutral objective overlap bands only.
  - `proofread` mode prioritizes dropped facts and formatting blockers while automatically ignoring config-only `max_verbatim_rate` caps so high-overlap proofreading is never nagged to rewrite.
  - `polish` and `rewrite` modes tailor review guidance to local rhythm vs. high-overlap carry-over.
- **Left Gate (Literal Overlap & Patchwriting Detection)**:
  - Exact sentence match rate (`verbatim_rate`), punctuation-stripped & `SequenceMatcher` fuzzy near-copy detection (`near_verbatim_rate`, aligned across Python CLI and browser JS), **6-gram punctuation-stripped copy coverage (`ngram_copy_rate`)**, suffix-automaton longest identical span, and intro-vs-body duplication with dual line numbers.
- **Right Gate (Side-by-Side Fact & Context Locator)**:
  - Key number retention supporting positional 4-digit Chinese years (`一九九八年` ↔ `1998年`, `二〇〇八年` ↔ `2008年`) and Chinese↔Arabic quantities (`三万两` ↔ `3万两`).
  - **2-column `fact_review_pairs` locator**: pairs original and revised lines side by side (or marks `"待定位"` / `unlocated` when no reliable match exists) for dropped/altered numbers, missing entities/names, **same-sentence participant order swaps (`role_order_swap`, e.g., who lent money to whom)**, and **clause-level negation polarity flips (`negation_flip`, e.g., "did not sign" → "signed")**.
- **Hard Degeneration Blockers (`--fail-on-blocking`)**:
  - Distinguishes normal character dialogue (`"好的，妈，我明天就回家。"`) from genuine LLM delivery wrappers (`"好的，以下是改写后的正文："`), Markdown syntax leaks (`**bold**`/`###`), meta-discourse leaks, unmatched CJK punctuation pairs, and abrupt truncation.
- **Privacy-Preserving Feedback Summary (`--feedback-summary`)**:
  - Exports only version, entry surface, rule IDs, line numbers, and aggregate counts — stripping all filenames, paths, prose excerpts, character names, story numbers, and matched wordlist terms.

---

## Quick Start

### 1. Browser Checker (Online or Offline)

- Open the **[hosted browser checker](https://xgmt1234.github.io/novel-revision-checker/)** to try the built-in samples immediately. Visiting the hosted page requests static assets from GitHub Pages (which logs visitor IPs as standard static hosting), while all manuscript analysis runs inside your browser with no backend upload.
- For unpublished drafts requiring zero network traffic, save [`docs/index.html`](docs/index.html) locally and open it offline.

### 2. CLI (Python 3.9+, Zero Dependencies)

```bash
# Compare a revised chapter against its original with rewrite task guidance + HTML report
python3 novel_check.py examples/ch01_fake_revision.txt \
  --original examples/ch01_original.txt \
  --task rewrite \
  --style-ref examples/style_reference.txt \
  --keep-terms "陈屿,周伯" \
  --builtin-wordlist \
  --html report.html

# Proofread mode (allows high literal overlap while checking formatting and dropped facts)
python3 novel_check.py revised.txt --original original.txt --task proofread --fail-on-blocking

# Enforce delivery gates in CI or scripts
python3 novel_check.py examples/ch01_good_revision.txt \
  --original examples/ch01_original.txt \
  --task rewrite --min-chars 400 --max-verbatim-rate 0.2 --fail-on-blocking

# Batch-check a directory (unpaired or ambiguous chapter matches fail explicitly)
python3 novel_check.py ./revised_chapters/ --original-dir ./original_chapters/ \
  --min-chars 2100 --max-verbatim-rate 0.25 --fail-on-blocking --json

# Export a zero-manuscript-leakage diagnostic summary for bug reports
python3 novel_check.py revised.txt --original original.txt --feedback-summary
```

### Verified Example Benchmark (`examples/`)

| Sample vs. `ch01_original.txt` | Exact Rate | 6-gram Coverage | Effective Copy Rate (CLI & Web) | Legacy JSON Verdict | Lost Numbers / Terms | Blockers | Gate (`--max-verbatim-rate 0.2 --fail-on-blocking`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ch01_fake_revision.txt` | 11.8% | **51.1%** | **51.1%** | `near-copy` | 4 nums, `周伯` | **3** | **FAIL (exit 1)** |
| `ch01_good_revision.txt` | 0.0% | **2.1%** | **2.1%** | `thorough rewrite` | **0** | **0** | **PASS (exit 0)** |

### 3. Install as an Open Agent Skill or Local CLI Package

```bash
npx skills add xgmt1234/novel-revision-checker
# Or install the CLI package (bundles platform_review_hints.json in wheels)
pip install --no-deps .
novel-check --version
```

---

## Interpreting Results & Boundaries

- **No silent false passes**: An empty revision, or an absent, ambiguous, or empty reference in paired mode (`--original` / `--original-dir`), explicitly fails the affected chapter. Explicit CLI similarity caps or `--keep-terms` require a reference; config-only comparison rules are skipped with a notice in standalone mode.
- **Heuristic limits**: Literal overlap bands and `fact_review_pairs` help authors locate lines worth re-reading; they cannot prove plot fidelity, literary quality, or authorship, nor do wordlist hints predict platform moderation outcomes.
- **Report privacy**: Standalone `--html` reports embed manuscript text — do not attach raw HTML reports to public issues. Use `--feedback-summary` instead.

## Testing

```bash
python3 -m unittest discover -s tests -v
python3 scripts/verify_revision_gate.py
```

## License

MIT
