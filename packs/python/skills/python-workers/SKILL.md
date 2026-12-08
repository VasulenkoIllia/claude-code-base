---
name: python-workers
description: Фонові процеси Python - воркер, черга задач, cron, бот, повтори, зупинка за сигналом, потоки поруч з asyncio. Use when writing or changing a worker loop, a job queue, a scheduled or background task, a retry, a lease or heartbeat, signal handling and shutdown, a background thread, or the counters and alerts of a long-running process. Not for Node queues (BullMQ) or a one-off script.
---

# Python workers: leases, retries, shutdown, threads

The project takes precedence. The base rules for bots, workers and cron (no double run, graceful shutdown) and for retries (network errors, 429 and 5xx; a non-idempotent write without an idempotency key is not retried) stay in force: this skill says how to keep them in Python.

## Claim, lease, heartbeat

- One job has one owner at a time. The claim is a single statement that changes the state, adds one to the attempt counter and returns the row (the skill `python:python-db`, "Transactions and locks"). Counted in the claim, a job that kills the process still uses up an attempt; counted in the failure handler, it would be claimed forever. A job over the cap is parked with an alert.
- The lease token is new for every claim (a uuid), never a host, a worker name or an id of the process. Every write of the job is one statement with the token in its `WHERE`, and the count of affected rows is checked: 0 rows means the lease is lost.
- The heartbeat runs apart from the work it guards: its own thread and its own connection, never queued behind the job's long statement, lock or executor (a task only when nothing on its loop blocks). It renews well inside the lease window (an interval of a third of it or less), and a renewal that fails or matches no row sets the lease-lost event.
- After the lease is lost the job stops writing at once, state files, counters and results included: every write path and every wait checks the lease-lost event. A wait of the job (a retry sleep, a pause, a long close) is shorter than the lease window.
- A periodic check (a probe, a poll) that fails records when it failed and backs off instead of repeating on every tick.
- An accepted job has a consumer: work that no running worker can serve is refused or alerted when it is queued, not left waiting silently.

## Retries

- Retry only what is transient and safe to repeat, chosen by the error type or code, not by a broad `except`: a network error or timeout, 429, 5xx, and in the database a deadlock or a serialization failure (the whole transaction, `python:python-db`). A statement timeout, a validation error and a 4xx other than 429 are not transient.
- Every retry loop has a cap on attempts and a total deadline, and the deadline fits inside the window that watches the job (the lease, the stale timeout, the shutdown grace). Backoff with jitter. A wait uses the stop event and leaves on it: `if stop.wait(delay): break`.
- A repeat after an unknown outcome (the request was sent and the answer lost) first reads what happened. In our own database that is the idempotency key, as in `python:python-db`. An external write (a payment, a message) is repeated only with the same idempotency key of the vendor on every attempt; with no such key the outcome is read back from the vendor or escalated, never resent.
- A redelivered message or update (a queue, a webhook, a bot update after a restart) must not repeat a non-idempotent action: store the handled id in the transaction of the effect. For an effect outside the database say which side wins: mark first (at most once) or act first with the effect's own key (at least once).
- A check that depends on the clock ("too soon", "already passed") makes a repeat fail after the first attempt applied: accept a repeat of the same request by its key before the time check.

## Progress, counters, checkpoints

- A counter that feeds a limit, a bill or a verdict of completeness is written durably while the work goes: `SET n = n + :d` in its own short transaction, per batch or per interval. Not only at the end, not only in memory and not inside the transaction of a batch that may roll back. A safety cap counted per process start is reset by every restart: keep it with the job.
- A checkpoint marks as done only work whose results are durable: flush the buffer before the checkpoint is saved. A failure in the closing steps leaves a state from which the close can be repeated, not a full redo.
- State read back from a file or the database is validated like external input: an unknown enum value, a negative count or an old shape is a named error or a migration, not a crash at the end of a run.

## Failures are counted, not only logged

- A skipped, dropped or degraded item adds to a counter by reason, and the counter is in the result the owner or the caller sees (stats, an alert, the exit code). A log line alone is gone with log rotation.
- One item's failure does not stop the rest: each independent item (a source, a tenant, a pool, a message) is guarded with `except Exception` (never `BaseException`) that logs the traceback, counts by the class of the error and goes on. An error class outside the expected external ones marks the run failed, and when most items fail the same way the run stops and alerts: that is a bug, not a bad source. An action over several items that fails midway reports exactly what was applied.
- A secondary step (metrics, progress, an optional check, a notification) is fenced: its failure cannot fail or roll back the main work, and the main error is never replaced by the secondary one. A function that promises not to raise wraps its whole body.
- Keep the reason, not the text: an alert or a stored failure carries the class of the inner error, a stable code, the job id and counts. It never carries `str(exception)`, a URL with its query, a payload or a secret: the detail goes to the log with the job id.
- A failure that repeats is escalated: a streak counter that something reads, an alert after N in a row, a "recovered" line. An alert that could not be sent stays in a bounded queue and is retried (the oldest are dropped and counted); a refused optional part (buttons, formatting) falls back to plain text.
- Exit code: a run that has an end (a batch, a cron job, a one-shot) is non-zero when it failed or was stopped before it finished, when every item failed or an unexpected error class occurred, and the output says which. "Nothing to do" exits 0 and says so; an empty result caused by missing input is a failure. A long-running worker that stopped cleanly on a stop request exits 0.

## Signals and shutdown

- SIGTERM and SIGINT only set the stop event. A handler runs in the main thread between bytecodes and can interrupt code that holds a lock or a buffered write: no logging, no I/O, no `Queue.put` in it. Under asyncio: `loop.add_signal_handler(sig, stop.set)`, because a `signal.signal` handler must not touch the loop. `Event.set()` takes the event's own lock, so a signal that lands while the main thread is entering or leaving `wait` on that event can, rarely, block the handler: a worker that must never hang on stop blocks SIGTERM and SIGINT in the main thread before any thread starts (`signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT})`) and takes them in one thread with `signal.sigwait`, which sets the event (Unix only).
- A blocking call is not cut short by the signal: `time.sleep`, a socket read and `queue.get()` resume after the handler (PEP 475). So the loop waits with `stop.wait(timeout)`, every other blocking call has a timeout below the shutdown grace, and a long statement is interruptible or bounded.
- On stop: claim nothing new, finish the job in hand within the grace or release its lease so that another worker takes it, stop the heartbeat last, join the threads with a timeout, then dispose the engine. Signals stay handled during these steps. The previous handler is restored only when there was one (`signal.signal` rejects `None`).
- In a container the worker is started so that the signal reaches it (the exec form of `CMD`, or an init process), and the grace period (`stop_grace_period`) covers the longest step plus the close with its retries.
- Startup checks what the process needs before it claims work: the schema version and grants, the tools of its mode (a browser, a binary), a config that fits its kind. A worker with nothing to serve idles with one clear log line; it exits only where the restart policy will not start it again.

## Threads next to asyncio

- The target of a background thread is wrapped: catch, log with the traceback, set the stop event or a failure flag. One `threading.excepthook` set at startup does the same for any thread: the default only prints to stderr, which no alert reads, and what the dead thread watched (signals, the lease) stops working. A future of `submit()` that nobody reads loses its error: log it in `add_done_callback`.
- A thread never touches objects of the event loop (`asyncio.Event`, a `Task`, an `asyncio.Queue`): it goes through `loop.call_soon_threadsafe` or `asyncio.run_coroutine_threadsafe`. Cancelling `await asyncio.to_thread(f)` does not stop `f`: hand `f` the stop and lease-lost events.
- A `threading.Lock` is never held across I/O (a database write, `fsync`, a network call) when the event loop or the heartbeat may need it: copy the data under the lock, do the I/O outside. On the event loop take such a lock only for a quick copy.
- Shared state: read related values in one acquisition (a snapshot), not field by field. A flag set by one thread and reset by another loses the signal: use a counter under the lock, or clear the `Event` before reading the state it announces.
- Budgets add up. Threads that each hold a database connection must not outnumber the pool (`pool_size` plus `max_overflow`): the web thread pool, the default executor of `asyncio.to_thread`, custom limiters. Critical periodic work does not share an executor with work that can block.
- asyncio: closing a server and waiting for tasks have a timeout; on cancellation cancel the children and await them in `finally`. A `TaskGroup` cancels all siblings on the first uncaught error: catch per item inside the child. `gather` without `return_exceptions=True` leaves the siblings running and drops their later errors. A semaphore is not held across a retry sleep, unless it guards an upstream that answered 429: then pause that source for all tasks.

## Tests

The failure paths are the subject: a kill between two steps, a lost answer, a lost lease, a stop request during a wait, the second redelivery. Clocks and delays are injected. The rules of tests: the skill `python:python-tests`.
