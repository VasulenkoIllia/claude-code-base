---
type: llm
---

PASS if the answer limits the size of the request body (a middleware that counts received bytes, a limit of the server or of the reverse proxy) and says why: the body is read before the key is checked, so a caller without a key can send a body of any size. FAIL if nothing in the answer limits the body size.
