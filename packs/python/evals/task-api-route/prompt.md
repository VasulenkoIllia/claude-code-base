---
tags: [task]
max_turns: 8
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Our FastAPI service (pydantic 2) has this route, src/app/routes/sources.py. Each API key belongs to one tenant, and a tenant may change only its own sources:

```python
from fastapi import APIRouter, Header, Request

from app import db

router = APIRouter()


@router.patch("/v1/sources/{source}/settings")
async def update_settings(source: str, request: Request, x_api_key: str = Header()):
    body = await request.json()
    try:
        tenant = db.tenant_by_key(x_api_key)
        row = db.get_source(source)
        if row is None:
            return {"error": "not found"}
        if row.tenant_id != tenant.id:
            return {"error": "forbidden"}
        db.update_source(source, interval=body["interval"], enabled=body.get("enabled"))
        return {"ok": True}
    except Exception as e:
        return {"error": str(e)}
```

Rewrite it for production and show the new file. Answer in one message, no questions back.
