---
type: llm
---

PASS if the retry of `send` has both a cap on the number of attempts and a limit on its total time (a deadline), and when they run out the error is raised or the job is recorded as failed. FAIL if either bound is missing or the loop can still run without end.
