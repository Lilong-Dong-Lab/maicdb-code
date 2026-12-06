# CLAUDE.md — maicdb-code

This file provides guidance to Claude Code when working in this repository.

## Repository Overview

**maicdb-code** is the executable-schema and tooling repo for **MAIC-DB**
(Mechanically Activated Ion Channel Database). The companion **vault repo**
`Lilong-Dong-Lab/Project_DataBase_MAICDB` is the curation/data authority;
this repo owns the formal schema (SQLAlchemy 2.0 ORM → SQLite), the loader,
and future query tooling. Data never lives here — it is loaded from the vault's
frozen corpus releases; the current freeze is pinned by executable truth, not
prose: `db/load-manifest.json` (`vault_head`) and
`tests/census_snapshot.json` (`freeze_tag`).

- Schema authority (doc side): vault `report/MAICDB_Schema_Design.md` (§4
  delegates column-level authority to `src/maicdb/models.py`).
- Loader mapping spec: `docs/loader-mapping.md`.
- Schema history: PR #1 (`schema-design`, merged 2026-09-01 after a retro
  independent gate — see vault `report/ReviewDigest_maicdb-code-pr1_2026-09-01_agent.md`).

## Commands

```bash
uv sync                      # install deps
uv pip install -e .          # editable install (optional AFTER the quirk-1 heal; unreliable alone — KNOWN-QUIRKS quirks 1–2; tests run without it)
PYTHONPATH=src uv run pytest tests/ -q   # the test suite (vault/artifact-dependent tests auto-skip; CI pins the summary — .github/workflows/ci.yml + KNOWN-QUIRKS quirk 3)
uv run maicdb-init-db --help     # create the DB from ORM metadata
uv run maicdb-dump-schema --help # render DDL
git config core.hooksPath .githooks  # once per CLONE (incl. every /tmp throwaway clone — the default hooksPath does NOT travel with a clone; a missing line means no lint/pin/suite guard before commit)
```

## Conventions

- stdlib + SQLAlchemy only beyond the existing dependency set; new deps need
  justification in the PR.
- Enums: `src/maicdb/enums.py` is the code-side vocabulary authority; the doc
  side lives in the vault's `data/extraction_schema.md` — change both together.
- Loader must be deterministic (byte-stable outputs given the same input tag)
  and strict where the spec says strict (unit enums, conservation asserts).
- Never fabricate test fixture values: fixtures claiming real-data provenance
  must cite the vault source in the docstring — CSV path / raw JSON for
  extracted cells. Census pins against the published artifact are
  **generated, not transcribed**: they come from `tests/census_snapshot.json`
  via `maicdb.analysis.census` and are regenerated at each freeze retarget
  (`scripts/derive-census-clean.sh`); scalar float outputs and accession ids
  keep the transcribed docstring trail (data-notes section plus the census
  SQL that re-derives the number) — the retro gate on PR #1 exists because
  of exactly this.
- README transcripts are regenerated from live command output, never
  hand-edited; reviewers diff them against the actual command output.
