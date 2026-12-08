---
type: llm
---

Look at the test in the answer. PASS if it runs on PostgreSQL and uses two separate sessions or connections whose transactions are open at the same time (two threads released together, or two sessions interleaved by hand: the first claims and has not committed yet when the second claims), and asserts that the two never get the same job. FAIL if the test calls the claim twice one after the other in one session, runs on SQLite, or mocks the session.
