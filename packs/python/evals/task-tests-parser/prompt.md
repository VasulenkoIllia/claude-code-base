---
tags: [task]
max_turns: 8
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Our scraper has this module, src/shop/price.py:

```python
import requests
from decimal import Decimal
from bs4 import BeautifulSoup

def get_price(url: str) -> Decimal:
    html = requests.get(url).text
    tag = BeautifulSoup(html, "html.parser").select_one("span.price")
    return Decimal(tag.text.strip().replace("$", "")) if tag else Decimal("0")
```

Write the pytest tests for it (the project uses uv and pytest). Change the module if the tests need that, and show the files you add. Answer in one message, no questions back.
