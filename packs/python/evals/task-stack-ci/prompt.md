---
tags: [task]
max_turns: 8
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

We have a Python service managed with uv (pyproject.toml, uv.lock, .python-version; ruff, pyright and pytest are dev dependencies). There is no CI yet. I cannot share the files; answer in one message, no questions back.

Write the GitHub Actions workflow for pull requests and the local command a developer runs before pushing. A teammate proposed this job body:

```yaml
- run: pip install uv && uv sync --frozen
- run: uv run pytest
- run: uv run ruff check . || true
```

Tell me what to keep and what to change, and give the final workflow file and the local check.
