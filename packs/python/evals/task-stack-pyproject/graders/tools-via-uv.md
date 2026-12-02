---
type: llm
---

PASS if the development tools are added only through uv into the dev dependency group (so uv.lock pins them) and the commands that run them use `uv run`. FAIL if the answer installs a tool with pip or pipx, proposes a requirements file, or runs the lint or the tests of the project through an unpinned `uvx`.
