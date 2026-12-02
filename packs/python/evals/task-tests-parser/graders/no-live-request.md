---
type: llm
---

PASS if no test in the answer makes a real HTTP request: the page content comes from a file saved in the repository or from text in the test, and any test of the fetching code replaces the HTTP layer. FAIL if any test would reach a real URL.
