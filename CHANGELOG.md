# Changelog

All notable changes to this project will be documented in this file.

## [0.6.0] - 2026-12-30

### Fixed
- **Prevented silent false passes in paired & empty-input modes**:
  - Chapters missing an original counterpart or matching multiple ambiguous same-chapter-number files under `--original-dir` now fail explicitly instead of reporting `PASS`.
  - Empty or whitespace-only revised drafts, original references, and `--style-ref` files now report clear failure messages instead of producing a `"thorough rewrite"` verdict or `KeyError` crash.
  - Explicit CLI comparison flags (`--max-verbatim-rate`, `--keep-terms`) now require `--original` or `--original-dir`, while config-only comparison rules emit a skip notice in standalone mode.
- **Cross-surface Web (`docs/index.html`) and CLI (`novel_check.py`) parity**:
  - Updated browser punctuation stripping (`PUNCT_RE = /[^\p{L}\p{N}]+/gu`) so CJK curly quotes (`“”`) no longer break 6-gram coverage on merged dialogue lines.
  - Aligned browser fuzzy sentence similarity with Python's `difflib.SequenceMatcher` algorithm (`sequenceMatcherRatio`), producing identical `effective_copy_rate` and `ngram_copy_rate` across built-in benchmark chapters (`51.1%` on fake revision, `2.1%` on good revision, `100.0%` on merged dialogue).
- **Positional Chinese year & number normalization**:
  - Added positional digit-by-digit parsing for Chinese years and room numbers (`一九九八年` ↔ `1998年`, `二〇〇八年` ↔ `2008年`, `三〇二室` ↔ `302室`) while preserving quantity parsing (`三万两` ↔ `3万两`).
- **Dialogue false-positive elimination**:
  - Narrowed `CHAT_RESIDUE_RE` in both Python and browser JS so natural spoken replies (`“好的，妈，我明天就回家。”`, `"如果你需要，我可以帮你搬家。"`) pass cleanly while genuine LLM delivery wrappers (`"好的，以下是改写后的正文："`) remain blocked.
- **Wheel packaging resource bundling**:
  - Bundled `wordlists/platform_review_hints.json` under `_novel_revision_checker_data` in built wheels and added an explicit error (exit code `2`) if `--builtin-wordlist` is requested when data files are missing.

### Added
- **Task-oriented result interpretation (`--task proofread|polish|rewrite` & web selector)**:
  - Reports neutral objective overlap bands when unspecified; tailors review priorities for `proofread` (校对), `polish` (润色), and `rewrite` (重写).
  - `proofread` mode automatically relaxes config-only `max_verbatim_rate` thresholds so high-overlap proofreading is not urged to rewrite.
- **Side-by-side fact & context locator (`fact_review_pairs` in CLI, HTML report, and browser checker)**:
  - Pairs original and revised sentences with line numbers (or `"待定位"` / `unlocated` when no reliable match exists) for dropped/changed numbers (`number_change`), missing names/terms (`entity_missing`), same-sentence participant order swaps (`role_order_swap`, e.g. "who lent to whom"), and clause-level negation polarity flips (`negation_flip`, e.g. "did not sign" → "signed").
- **Zero-manuscript-leakage diagnostic summary (`--feedback-summary` & previewable web box)**:
  - Exports only version, entry surface, sanitized gate/rule IDs, line numbers, and counts — omitting filenames, paths, prose snippets, character names, story numbers, and matched wordlist terms.
- **Independent 16-case release verification gate (`scripts/verify_revision_gate.py`)**:
  - Integrated wheel build, offline wheel installation check, and CLI/Web Node.js parity checks into `.github/workflows/ci.yml` across Linux and Windows.
- **Clearer UX & honest capability boundaries**:
  - Added prominent online trial and offline single-file download links, manual intro paragraph boundary control (`导语段数`), clickable line-jump anchors in `docs/index.html`, neutral expression labels, HTML report privacy reminders, and explicit semantic review notices.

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
