---
type: llm
---

PASS if the answer says that both pyproject.toml and uv.lock go into the commit, and it nowhere recommends installing the packages with pip or `uv pip install`, adding them to a requirements file, or editing uv.lock by hand. FAIL otherwise. Mentioning pip only to say that it must not be used is fine.
