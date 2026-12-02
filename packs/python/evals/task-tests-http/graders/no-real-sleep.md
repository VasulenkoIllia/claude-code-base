---
type: llm
---

PASS if no test waits in real time: the delay between retries is injected (a sleep function or a clock passed in) or `time.sleep` is patched for the tests. FAIL if a test with retries would really sleep.
