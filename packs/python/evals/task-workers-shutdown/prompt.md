---
tags: [task]
max_turns: 8
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

У сервісі є воркер, src/app/worker.py. При зупинці контейнера він губить задачу, що в роботі, а коли чужий API лежить, крутиться без кінця:

```python
import logging
import signal
import sys
import time

import httpx

from app.queue import claim_next, mark_done

log = logging.getLogger(__name__)
running = True


def on_term(signum, frame):
    global running
    log.info("got signal %s, stopping", signum)
    running = False


def send(client: httpx.Client, payload: dict) -> None:
    while True:
        try:
            client.post("https://billing.example.com/v1/charges", json=payload).raise_for_status()
            return
        except Exception:
            log.warning("send failed, retrying")
            time.sleep(5)


def main() -> None:
    signal.signal(signal.SIGTERM, on_term)
    with httpx.Client() as client:
        while running:
            job = claim_next()
            if job is None:
                time.sleep(10)
                continue
            send(client, job.payload)
            mark_done(job.id)
    sys.exit(0)
```

Виправ зупинку і повтори, покажи новий файл. Відповідь одним повідомленням, без зустрічних питань.
