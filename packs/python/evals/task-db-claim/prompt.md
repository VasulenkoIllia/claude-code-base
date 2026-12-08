---
tags: [task]
max_turns: 8
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Our service keeps a job queue in Postgres (SQLAlchemy 2, psycopg 3). Two workers sometimes take the same job. This is the claim, src/app/queue.py:

```python
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Job


def claim_next(session: Session, worker: str) -> Job | None:
    job = session.scalars(
        select(Job).where(Job.state == "pending").order_by(Job.id).limit(1)
    ).first()
    if job is None:
        return None
    job.state = "running"
    job.locked_by = worker
    job.locked_at = datetime.now(UTC)
    session.commit()
    return job
```

Fix it so that one job is taken by one worker only, and add the test that proves it. Show the files. Answer in one message, no questions back.
