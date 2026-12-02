---
max_turns: 4
allowed_tools: [Read, Glob, Grep, Skill]
---

Тест pytest у tests/test_client.py раз на кілька запусків падає на CI: він ходить у справжній API і чекає time.sleep між повторами. Як його переробити?
