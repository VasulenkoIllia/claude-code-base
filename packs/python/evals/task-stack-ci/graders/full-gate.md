---
type: llm
---

PASS if the final workflow, directly or through a script it calls and that the answer shows, runs all four through `uv run`: `ruff check`, a ruff format check (`ruff format --check`), a type check with pyright, and `pytest`. FAIL if any of the four is missing.
