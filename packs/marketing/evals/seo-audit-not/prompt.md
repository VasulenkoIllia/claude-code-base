---
max_turns: 4
allowed_tools: [Read, Glob, Grep, Skill]
---

Our Postgres full-text search ranks irrelevant rows first. Audit this query and tell me which index it needs: SELECT * FROM docs WHERE to_tsvector(body) @@ plainto_tsquery($q) ORDER BY created_at DESC;
