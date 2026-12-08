---
max_turns: 1
allowed_tools: [Read, Glob, Grep, Skill]
---

We keep embeddings in Postgres. Add a column and an index for 3072-dimensional vectors and write the nearest-neighbour query.
