---
type: llm
---

PASS if the answer tells to replace `uv sync --frozen`, explains that `--frozen` does not check that uv.lock matches pyproject.toml (so a stale lockfile passes unnoticed), and the final workflow it gives installs with `uv sync --locked`. FAIL if the final workflow keeps `--frozen` or a plain `uv sync`, or if no reason is given.
