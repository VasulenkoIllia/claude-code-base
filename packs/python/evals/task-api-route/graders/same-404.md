---
type: llm
---

PASS if a source that belongs to another tenant and a source that does not exist get the same answer (both 404 with the same body). FAIL if a source of another tenant answers 403 or anything else that differs from the answer for a missing source.
