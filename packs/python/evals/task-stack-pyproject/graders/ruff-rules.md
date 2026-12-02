---
type: llm
---

PASS if the ruff configuration selects rule sets beyond the defaults that include at least the security rules (`S`), bugbear (`B`) and import sorting (`I`), and its per-file ignores, if any, only allow `assert` in tests. FAIL if the rule selection is left at the defaults, or if whole rule families are ignored outside tests.
