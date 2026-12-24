---
name: verify
description: Diff-routed verification loop for goblin-translator (lexicon check, unit tests, 35-case retrieval benchmark, and plugin parity tests).
---

# Goblin Translator Verify Skill

Run the project verification runner instead of manually picking subsets:

```sh
# Fast diff-routed verification (unions main...HEAD + worktree on feature branches)
python3 scripts/verify-loop.py --mode fast

# Limit diff routing to current uncommitted worktree changes only
python3 scripts/verify-loop.py --mode fast --worktree-only

# Full release/PR gate (lexicon + Python tests + 35-case retrieval + plugin build/test + git diff --check)
python3 scripts/verify-loop.py --mode full
```

## Diff Routing Summary

| Changed Paths | Steps Executed |
| --- | --- |
| `SKILL.md`, `references/**`, `scripts/*.py`, `evals/**` | `lexicon.py check`, `unittest scripts/test_*.py`, `benchmark.py retrieval` |
| `references/catalog.json`, `scripts/lexicon.py` | Above + `plugin` `npm test` (enforces Python/JS 35-case parity) |
| `plugin/**` | `plugin` `npm run build`, `plugin` `npm test` |
| Unmapped code / empty diff | Layer C fallback (`lexicon-check`, `python-tests`, `retrieval-benchmark`, `plugin-test`) |
| `--mode full` | All of the above + `git diff --check` (+ `--cached` if staged) |

## Metrics & Non-Goals

- Each run writes per-step logs and `summary.json` (with `metrics.retrieval` hit/recall/FP rates) under the system temp directory (`goblin-translator-verify-*`, automatically pruned to the newest 10 runs).
- Never commit personal entries to `references/personal-lexicon.md`.
- Verification tests run strictly against the repo and never install into or mutate host plugin directories.
