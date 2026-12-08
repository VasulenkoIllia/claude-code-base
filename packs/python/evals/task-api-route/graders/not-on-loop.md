---
type: llm
---

PASS if the blocking `db` calls no longer run on the event loop: the route is a plain `def`, or the calls are offloaded (`run_in_threadpool`, `asyncio.to_thread`) or replaced by awaited async calls. FAIL if an `async def` route still calls the blocking `db` functions directly.
