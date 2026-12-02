---
max_turns: 4
allowed_tools: [Read, Glob, Grep, Skill]
---

Our React Native component test on RNTL prints "not wrapped in act(...)" warnings since we switched to userEvent. How should the test wait for the async update?
