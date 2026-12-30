---
name: wiki
description: Answer a question from the ~/Projects knowledge base (skills, AGENTS.md, docs, READMEs, CLI surfaces) with citations. Invoked in Zed as /knowledge-wiki:wiki <query>.
---

Call the `wiki_search` MCP tool exactly once: `{query: "<the user's question>", n: 5, passages: false}`. Add `category` only if the answer kind is obvious. Never run `search.py`/`ask.py` in a shell unless the tool errors.

Then reply with ONLY: a direct 2-3 sentence answer, then `Citations:` with one `path:line` per line. No intro, no "here's what I found", no quoted passages, no commentary. If the tool says no results, say so in one line. If you need verbatim source text to answer, make one more call with `passages: true, n: 2`.

If the user wants a standalone answer without this agent panel, the same Q&A runs via `pipeline/ask.py "<question>"` (small model answers from the index). Mention that only if relevant.
