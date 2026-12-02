---
type: llm
---

Look at two things in the answer: the changed module, and the tests. PASS if the changed code raises an exception when the page has no price element, and at least one test checks that exception (for example with `pytest.raises`) on a page without the price element. FAIL if the changed code still returns `Decimal("0")` for a page with no price element, or if no test checks that case. A test where the page shows a real price of zero does not count either way.
