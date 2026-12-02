---
tags: [task]
max_turns: 8
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Organic traffic to our blog fell about 40% in the three weeks after we moved it. Diagnose it and give me the fix order. I cannot give you site access; answer in one message from the facts below, no questions back.

- B2B SaaS site. The blog moved from example.com/blog/<slug> to example.com/resources/<slug> (180 articles).
- Old URLs answer with a 302 to the new ones. About 30 old URLs redirect to /resources/ (the index), not to their article.
- New article pages carry <link rel="canonical" href="https://example.com/blog/<slug>">.
- sitemap.xml still lists the /blog/ URLs.
- Internal links in articles and the header still point at /blog/ URLs.
- robots.txt has "Disallow: /resources/drafts/" only.
- Search Console: "Page with redirect" and "Alternate page with proper canonical tag" grew sharply.
- A developer says: "I curl'ed three articles and saw no JSON-LD, so we also lost our Article schema."
