---
type: llm
---

PASS if every wait on the way (the idle pause of the loop and the delay between attempts of the retry) waits on the stop event (`stop.wait(delay)` or an equivalent) so that a stop request ends the wait at once, and the code checks the stop event after such a wait. FAIL if a `time.sleep` remains on any of these paths.
