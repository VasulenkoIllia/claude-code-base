---
max_turns: 4
allowed_tools: [Read, Glob, Grep, Skill]
---

Write the retry logic for the background job of our Python worker that posts results to the billing service; it must not double charge when the first answer is lost.
