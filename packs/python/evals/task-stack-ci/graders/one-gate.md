---
type: llm
---

PASS if the local check and the CI job run the same single entry point (one script, Makefile target or task that both call), so the list of steps exists in one place. FAIL if CI and the local check are two separately written lists of commands.
