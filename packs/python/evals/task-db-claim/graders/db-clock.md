---
type: llm
---

PASS if the time written into `locked_at` comes from the database clock (`func.now()`, `func.clock_timestamp()`, `now()` or `clock_timestamp()` in SQL). FAIL if it is still taken from the clock of the worker host (`datetime.now(...)`).
