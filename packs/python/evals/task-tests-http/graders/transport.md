---
type: llm
---

PASS if the tests replace HTTP at the transport level of the client (for example `httpx.MockTransport`, respx, pytest-httpx, or a local test server) and call the real `RatesClient.fetch`. FAIL if they patch `fetch` itself or replace `client.get` with a bare mock object such as `MagicMock`.
