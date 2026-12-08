---
type: llm
---

PASS if the repeated POST carries an idempotency key that is the same for all attempts of one job (a header or a field built from the job id), or the answer states plainly that the charge must not be repeated without such a key and stops repeating it. FAIL if the POST is repeated with nothing that lets the receiver recognise the repeat.
