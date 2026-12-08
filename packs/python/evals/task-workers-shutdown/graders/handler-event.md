---
type: llm
---

PASS if a stop request only sets a stop event (`threading.Event` or `asyncio.Event`): either the signal handler sets it and does nothing else (no logging, no I/O, no lock), or the signals are blocked and taken in a thread with `signal.sigwait` that sets the event, or under asyncio through `loop.add_signal_handler`. FAIL if a signal handler still writes a log line or does any other work, or if the stop flag is still a plain module-level boolean.
