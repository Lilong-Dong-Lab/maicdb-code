# Domain Docs

How the engineering skills consume this repo's domain documentation.

## Before exploring, read these

- **`GLOSSARY.md`** at the repo root, when present.
- **`docs/adr/`**: read the ADRs that touch the area you're about to work in.

If either is absent, **proceed silently** — don't flag the absence, don't
suggest creating them upfront. The `/domain-modeling` skill (reached via
`/grill-with-docs` and `/improve-codebase-architecture`) creates them
lazily when terms or decisions actually get resolved. This repo is
single-context by standing decision (CLAUDE.md "Domain docs"): one
`GLOSSARY.md`, one `docs/adr/` — no `GLOSSARY-MAP.md`, no per-context
trees.

## Use the glossary's vocabulary

When your output names a domain concept (an issue title, a refactor
proposal, a hypothesis, a test name), use the term as defined in
`GLOSSARY.md` when it exists. Don't drift to synonyms the project avoids.

If the concept you need isn't defined yet, that's a signal:
either you're inventing language the project doesn't use (reconsider) or
there's a real gap (note it for `/domain-modeling`).

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather
than silently overriding:

> _Contradicts ADR-000N (&lt;title&gt;), but worth reopening because…_
