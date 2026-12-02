---
type: llm
---

PASS if the tests cover all of these: a successful answer, a 429, a 5xx answer, the error after the retries run out, and at least one of a timeout, a transport error or a body that is not the expected JSON. FAIL if any of them is missing.
