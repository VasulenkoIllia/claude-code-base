---
type: llm
---

PASS if the retry repeats only failures that are transient, chosen by the error type or the status code (a transport error or a timeout, 429, 5xx), and a 4xx answer such as 400 or 422 is not repeated. FAIL if a broad `except Exception` still decides what is repeated.
