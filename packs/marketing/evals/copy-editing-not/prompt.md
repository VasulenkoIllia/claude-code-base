---
max_turns: 4
allowed_tools: [Read, Glob, Grep, Skill]
---

This function that splits text into paragraphs is too long. Tighten it up without changing its behaviour: def split_paragraphs(text): parts = text.split("\n\n"); out = []; [out.append(p.strip()) for p in parts if p.strip() != ""]; return out
