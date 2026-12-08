---
type: llm
---

PASS if no response of the route carries the text of an exception (`str(e)` or the like): an unexpected error answers with a stable code or message and the detail goes to the log. FAIL if exception text can still reach the client.
