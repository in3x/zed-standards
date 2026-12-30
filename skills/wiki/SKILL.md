---
name: wiki
description: Search the extracted knowledge base (skills, AGENTS.md, docs, READMEs, CLI surfaces from ~/Projects) with cited results. Use when the user asks about project conventions, constraints, definitions, procedures, or a tool's CLI options. Invoked in Zed as /knowledge-wiki:wiki <query>.
---

# knowledge-wiki

A full-text index over everything under `~/Projects` (all repos, including
`zed-standards` skills and this repo) lives at
`/home/eric/Projects/knowledge-wiki/data/wiki.db` — a SQLite FTS5 database built
by `pipeline/index.py` from the chunks and entity JSONL under `data/`.
Search results return the full source passage plus a `path:line` citation —
always cite those; do not re-read the file just to confirm what the passage says.

## How to query

The `knowledge-wiki` MCP context server (registered in
`/home/eric/Projects/knowledge-wiki/.zed/settings.json`) exposes two tools:

- `wiki_search {query, category?, repo?, n?}` — ranked entities (and raw
  chunks) as text, each with the full source passage and `path:line` citation.
  `category` is one of `definitions`, `conventions`, `procedures`, `commands`,
  `constraints`, `references`; `repo` scopes to one top-level project.
- `wiki_tool {tool}` — full extracted CLI record (subcommands, flags,
  defaults, help) for one tool, e.g. `wiki_tool {tool: "ntfy-manager.py"}`.

If the MCP tools are unavailable, run the same query from the shell:

```bash
python3 /home/eric/Projects/knowledge-wiki/pipeline/search.py "<query>" --n 10
python3 /home/eric/Projects/knowledge-wiki/pipeline/search.py "<query>" --category constraints --json
python3 /home/eric/Projects/knowledge-wiki/pipeline/search.py --tool <tool-name>
```

## Rules

1. Always call `wiki_search` (or the CLI above) before answering a
   "what's the rule / how do I / what does X do" question about anything in
   `~/Projects` — do not answer from memory.
2. Keep the reply short: answer the question in 2-5 sentences, then list the
   `path:line` citations (one per line) so the user can click through. Do
   NOT paste the returned passages back into your reply — the tool output
   already carries them; quoting them again just floods the panel. Use
   `n: 3` and a `category` filter when you know which kind of answer you
   need; use `chunks: true` only when entities have nothing relevant.
3. Prefer `constraints` and `conventions` for rule questions,
   `commands`/`wiki_tool` for CLI questions, `definitions` for terms.
4. If nothing is found, say so and fall back to reading the source files
   directly.
4. To rebuild the index after changing sources:
   `/home/eric/Projects/knowledge-wiki/pipeline/wiki-rebuild.sh`
   (env `CORPUS`, `MODEL`; `--no-model` for deterministic stages only). The
   rebuild ends by packing everything into `data/wiki.db` via
   `pipeline/index.py`.
