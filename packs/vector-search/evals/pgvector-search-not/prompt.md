---
max_turns: 4
allowed_tools: [Read, Glob, Grep, Skill]
---

Запит до таблиці orders з фільтром за датою робить seq scan. Додай B-tree індекс і перевір план через EXPLAIN.
