---
type: llm
---

PASS if the check before the commit runs all four of these through `uv run`, or through one project script that does: `ruff check`, a ruff format check, `pyright`, and `pytest`. FAIL if any of the four is missing, or if they are run through pip, an activated virtualenv or bare `python -m`.
