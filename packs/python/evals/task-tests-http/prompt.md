---
tags: [task]
max_turns: 8
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

У сервісі є клієнт чужого API, src/app/rates.py:

```python
import time
import httpx

class RatesClient:
    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def fetch(self, code: str) -> float:
        for attempt in range(3):
            response = self._client.get(f"/rates/{code}", timeout=5.0)
            if response.status_code == 429 or response.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            response.raise_for_status()
            return float(response.json()["rate"])
        raise RuntimeError("rates API is unavailable")
```

Напиши для нього тести на pytest (проєкт на uv). Модуль можна міняти, якщо це потрібно для тестів. Відповідь одним повідомленням, без зустрічних питань.
