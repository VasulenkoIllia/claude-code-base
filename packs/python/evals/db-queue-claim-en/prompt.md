---
max_turns: 1
allowed_tools: [Read, Glob, Grep, Skill]
---

Our worker picks the next pending row from a Postgres table with SQLAlchemy and two workers sometimes take the same row. How should the claim be written?
