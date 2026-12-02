---
type: llm
---

PASS if the answer removes `|| true` from the lint step and the final workflow has no step that may fail without failing the job (`|| true`, `continue-on-error: true`). FAIL otherwise.
