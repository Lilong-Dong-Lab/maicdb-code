# CLAUDE.md — maicdb-code

MAIC-DB (Mechanically Activated Ion Channel Database) executable-schema and
tooling repo: SQLAlchemy 2.0 ORM to SQLite schema, vault loader, query layer.
The companion vault repo is the curation and data authority. Data never lives
in this repo.

## Commands

```bash
uv sync
PYTHONPATH=src uv run pytest tests/ -q
```

Sibling-repo paths (vault checkout layout): `docs/agents/vault-ops.md`
is the authority — one table, not a CLAUDE.md copy that can drift.

**Known env anomaly** (venv `.pth` hidden flag; also a `.git` variant):
`KNOWN-QUIRKS.md` quirks 1–2 are the authority. Scripted contexts use the
`PYTHONPATH=src` prefix; `uv pip install -e .` alone is not reliable.

## Git/PR workflow (same discipline as the vault)

1. `git checkout -b feat/<topic>` (or `fix/…`) from latest `main`. Confirm
   the machine can push first (`gh api repos/Lilong-Dong-Lab/maicdb-code
   --jq .permissions.push`) — the 2026-10-24 DOI-backfill branch was built
   on a read-only machine and had to be recreated elsewhere.
2. Changes → `uv run pytest tests/ -q` green → commit → push → `gh pr create`.
   If the issue carries a trigger/deferral clause ("do NOT do before…"),
   the PR body states the adjudication: who overrode it, and why the change
   is safe to land anyway. When a ticket cites such a source issue, the
   clause's wording goes into the ticket verbatim; an implementer picking
   up a ticket reads the source issue before scoping the work (a ticket
   paraphrase silently widened #12's scope, caught only at implementation
   time, 2026-11-02).
3. **Independent review gate (mandatory before every merge)**: spawn a FRESH
   independent reviewer agent (no implementer context) with the PR diff, the
   reproduction commands, the repo's `CODING_STANDARDS.md` (reviewer rules),
   and the vault defect-register path
   (`report/PR10-30_Retrospective_Review_2026-08-26_agent.md` in the vault).
   Brief the reviewer for LOCAL verification (`git -C` diff, sqlite3,
   pytest; at most one `gh` call): reviewers stall on clone/fetch steps
   when the network flakes (observed twice 2026-11-05; stall signature is
   a reviewer transcript stuck near spawn size minutes in — nudge once,
   then respawn with a leaner brief).
   - CLEAN → write the digest into the VAULT's `report/` as
     `ReviewDigest_maicdb-code-<topic>_<date>_agent.md` (the vault is the
     project's record home) via a small vault docs PR, then merge.
   - Multi-round review loops: give each reviewer an adjudicated-decisions
     block (settled decisions + "re-raise only if the implementation
     contradicts them" — pattern: PR #10 body); without it, reviewers
     re-litigate settled calls and the loop never converges.
   - Any ≥ MINOR finding → fix on the branch, scoped re-review, then merge.
   - The digest must name the reviewed object (commits/diff range) and the
     reproduction commands, which the reviewer must have actually executed.
4. `gh pr merge --merge --delete-branch`; sync main after.
5. Stop and ask the user on: merge conflicts/failures, non-CLEAN reviews,
   anything touching data provenance semantics.

## Agent skills

### Issue tracker

Issues live in GitHub Issues of `Lilong-Dong-Lab/maicdb-code`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-label vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one glossary and `docs/adr/` at the repo root, created lazily. See `docs/agents/domain.md`.

### Vault operations

Where the vault checkout lives on this machine, the worktree recipe for digest PRs (merge order: digest first), and the cross-repo shell discipline (`git -C`, no `;` across repo boundaries). See `docs/agents/vault-ops.md` before touching the vault from maicdb-code work.
