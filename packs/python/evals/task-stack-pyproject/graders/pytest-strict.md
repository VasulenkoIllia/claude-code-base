---
type: llm
---

PASS if the pytest configuration both turns warnings into errors (for example `filterwarnings = ["error"]` or `-W error`) and turns on strict handling of markers or of the configuration (for example `strict = true`, `--strict-markers`, `--strict-config`). FAIL if either of the two is missing.
