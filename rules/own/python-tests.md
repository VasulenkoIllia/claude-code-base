---
paths:
  - "**/tests/**/*.py"
  - "**/test_*.py"
  - "**/*_test.py"
  - "**/conftest.py"
---
The project takes precedence. New and changed code only: don't rewrite or audit existing code, name a noticed violation in one line.
- First the skill `python:python-tests`, when the skill list has it.
- A new test must be able to fail: break the line it guards once (drop the check or the lock), see it red, undo that edit by hand (no `git checkout`, `restore`, `stash`: they erase uncommitted work); name in «Перевірено» what you broke.
- Each new reachable branch, `raise` and failure path gets a test; a concurrency guarantee (lock, unique key, order) is tested with two actors.
- Assert a hand-written value: not a constant against itself, not a value the code under test computed, not `all()` over a possibly empty list, not that a mock got what the test itself passed.
- No real clock, sleep, network or machine env (inject or patch), no shipped config, no dependence on test order.
