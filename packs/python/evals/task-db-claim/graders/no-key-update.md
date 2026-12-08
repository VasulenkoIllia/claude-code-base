---
type: llm
---

PASS if the row lock of the claim is `FOR NO KEY UPDATE` (in SQLAlchemy `with_for_update(key_share=True, ...)`, or these words in raw SQL). FAIL if the claim locks with a plain `FOR UPDATE` (`with_for_update` without `key_share=True`), or takes no row lock at all.
