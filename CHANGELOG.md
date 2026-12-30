# Changelog

All notable changes to this project will be documented in this file.

## [0.5.0] - 2026-12-30

### Added
- **Two-sided revision contract**:
  - Left gate (anti-near-copy): punctuation-stripped skeleton matching, fuzzy near-verbatim sentence matching (`--near-threshold`, default `0.85`), and 6-gram punctuation-stripped copy coverage (`ngram_copy_rate`) to catch sentence-splitting/merging patchwriting.
  - Right gate (anti-drift / anti-retcon): key numeric token retention with Chinese↔Arabic numeral equivalence (e.g., `三万两` ↔ `3万两`), `--keep-terms` validation, auto-extracted high-frequency character name loss alerts, and length/dialogue-ratio drift metrics.
  - Intro/lead vs. body Section 1 duplication detection (`--intro-threshold`, `--intro-paragraphs`).
- **Hard degeneration blocking layer (`--fail-on-blocking`)**: detects AI chat/draft residue, Markdown `**bold**`/`###` leakage, outline meta-discourse leakage, unmatched CJK quotation/bracket pairs, and abrupt end-of-chapter truncation; adds brick-wall paragraph (`>300 chars`) and choppy short-paragraph streak warnings.
- **Rhythm & style diagnostics**: sentence-length burstiness (`sentence_len_cv`, `sentence_len_std`, length buckets), AI cliché density per 1k chars (`--max-ai-density`), trailer-ending clichés, negation-parade detection, em-dash count, and author reference comparison (`--style-ref`).
- **Extensible platform review hints**: bundled neutral starter list `wordlists/platform_review_hints.json` (`--builtin-wordlist`) plus custom `.json`/`.txt` support (`--wordlist`).
- **Multi-chapter batch mode**: accepts multiple files or directories with `--original-dir` automatic pairing by filename or chapter number.
- **Standalone single-file HTML report (`--html`)**: zero-CDN offline report with color-coded sentence highlights and batch overview table.
- **Cross-version `.novel-check.toml` config**: uses `tomllib` on Python 3.11+ with a zero-dependency subset parser fallback for Python 3.9/3.10 (`.novel-check.example.toml` included).
- **Distribution & ecosystem assets**: open Agent Skill (`SKILL.md`, `agents/openai.yaml`, `AGENTS.md`), zero-dependency PEP 621 `pyproject.toml`, 100% client-side offline browser checker (`docs/index.html`), realistic test chapters (`examples/`), GitHub Actions CI matrix (Python 3.9/3.11/3.12 on Ubuntu & Windows), bilingual `README_EN.md`, issue templates, and `CONTRIBUTING.md`.

### Fixed
- Removed tracked `__pycache__/*.pyc` artifacts and added `.gitignore`.
- Fixed Chinese sentence splitting so closing quotes (`”」』`) and multi-character ellipses (`……`) stay attached to their sentence.
- Fixed overlapping AI marker double-counting (e.g., `嘴角勾起一抹` no longer also increments `嘴角勾起`).
- Added automatic file encoding detection (`UTF-8`, `UTF-8-BOM`, `GB18030/GBK`, `UTF-16`) for Windows novel-writing editors and UTF-8 `stdout`/`stderr` reconfiguration for Windows consoles.
- Converted `tests/test_novel_check.py` to standard-library `unittest` (21 tests passing via both `python3 -m unittest` and direct execution).

## [0.2.0] - 2026-12-30

### Added
- AI cliché frequencies, emotion-tag counts, `不是…而是…` pattern counter, ellipsis count, and short one-sentence paragraph ratio.
- Long-form AI collaboration workflow guide (`docs/writing-workflow.md`).

## [0.1.0] - 2026-12-30

### Added
- Initial zero-dependency Python 3.9+ CLI (`novel_check.py`) with character count, exact verbatim sentence rate, suffix-automaton longest common substring, internal duplicate sentence check, dialogue ratio, JSON output, and `--min-chars` / `--max-verbatim-rate` gates.
