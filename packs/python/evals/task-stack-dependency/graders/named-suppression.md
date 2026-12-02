---
type: llm
---

PASS if, for the import of the library without types, the answer rejects a bare `# type: ignore` and proposes either a suppression that names the specific pyright rule (for example `# pyright: ignore[reportMissingTypeStubs]`) together with a stated reason, or a typed wrapper or stub around the library. FAIL if it accepts a bare `# type: ignore`, or relaxes the pyright mode or configuration of the project.
