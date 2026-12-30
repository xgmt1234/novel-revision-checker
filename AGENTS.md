# AGENTS.md — Repository Maintenance Rules

This repository hosts **novel-revision-checker**, a zero-dependency Python 3.9+ deterministic QA gate and workflow guide for Chinese web-novel revision.

## Core Engineering Constraints

- **Zero third-party runtime dependencies**: Keep `novel_check.py` strictly on the Python 3.9+ standard library (`tomllib` fallback required for Python 3.9/3.10).
- **Deterministic & evidence-bound**: Never fabricate counts, rates, or benchmark numbers. Always execute `novel_check.py` and the test suite locally and report actual output.
- **License hygiene**: This project is MIT-licensed. Never copy prompts, wordlists, prose, or code from non-commercial (CC BY-NC) or proprietary repositories.
- **Single-file core readability**: Keep core CLI logic in `novel_check.py` clean and well-tested. Propose modularization in an issue/discussion before splitting packages.

## Verification Commands

Run before every commit or pull request:

```bash
python3 -m unittest discover -s tests -v
python3 tests/test_novel_check.py
python3 novel_check.py examples/ch01_good_revision.txt --original examples/ch01_original.txt --fail-on-blocking --builtin-wordlist --no-config
```

## Release & Review Checklist

- Update `README.md`, `README_EN.md`, and `CHANGELOG.md` whenever CLI flags or JSON report fields change.
- Ensure backward compatibility for existing JSON keys (`chars_excl_whitespace`, `verbatim_rate`, `longest_identical_span_chars`, `verdict`).
- Confirm GitHub Actions CI passes across Python 3.9, 3.11, and 3.12 on both Ubuntu and Windows.
