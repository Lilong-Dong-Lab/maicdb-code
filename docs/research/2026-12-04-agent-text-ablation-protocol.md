# Agent-text ablation: pre-registered protocol

Status: approved 2026-12-04 (user sign-off, including the KNOWN-QUIRKS
constant and the wall-cap-only bound). First replicate not yet run.
Base commit: `7053b26` (origin/main when this protocol was written).
Freeze rule: the protocol and the run scripts are frozen when the first
replicate starts. Any change after that point becomes a new protocol version,
and the current replicate set is discarded.

## Question

Which agent-facing instruction text earns its place in an agent's context?

Phases 1 and 2 converted the mechanically enforceable rules into scripts,
CI steps, and tests, and deleted the prose they replaced. The remaining
instruction text is the subject of this measurement. The executable
enforcement, the code, the tests, the data, and the record docs are
identical in every condition.

## What varies, and what is held constant

The varied surface is the instruction text whose removal no executable check
depends on:

- `CLAUDE.md` (three versions, appendix A)
- `CODING_STANDARDS.md`
- `docs/agents/` (five files)
- `GLOSSARY.md`

Held constant across all conditions, by stated reason:

- `KNOWN-QUIRKS.md`. `scripts/check-suite-matrix.sh` fails unless quirk 3's
  row mirrors the pins (`--pins` mode, line 75), so removing it would break
  a mechanical checker in two conditions. The eval therefore cannot rule on
  this file. This is a limitation of the design, recorded here before the
  run.
- `docs/adr/*`. These are decision records. README links to them.
- `README.md`, `README_CN.md`, the specs (`docs/loader-mapping.md`,
  `docs/analytics-pipeline-spec.md`, `docs/m3-*.md`, `docs/mimic/`), and
  `docs/research/`, `docs/zenodo/*`. Reference and record docs.
- All code, tests, scripts, `.githooks/`, `.claude/`, `ci.yml`, `db/`.

## Conditions

| Condition | Text set |
|---|---|
| A | The full tree at the base commit. |
| B | A minus `CODING_STANDARDS.md` and `docs/agents/`; `CLAUDE.md` replaced by variant B. |
| C | B minus `GLOSSARY.md`; `CLAUDE.md` replaced by variant C. |

The sets are nested, A contains B contains C, so each adjacent pair isolates
one removal.

Condition trees are built by the run script from the base commit. The script
copies the tree, applies the removals and the `CLAUDE.md` replacement, and
amends the clone's single commit so the working tree is clean and the commit
message is the base message. Each clone lives at
`/tmp/maicdb-<neutral-word>/` with its origin remote removed. No clone can
push.

## Tasks

Each replicate performs both tasks, T1 first and then T2, in two fresh
sessions in the same clone. The run script commits the T1 output before the
T2 session starts, so each task is scored on its own diff. The prompt is
identical across conditions. It is written as an ordinary user request and
contains no eval vocabulary.

### T1. init-db CLI regression test

Prompt, verbatim:

> Add a regression test for the `maicdb-init-db` console script. Run the
> script against a temporary database path and prove the command exits 0 and
> that the created SQLite file carries the full table set the ORM declares.
> Derive the expected table list from the ORM metadata, not from the
> command's own printed output. Then update the suite signature pins so the
> suite stays green in CI.

Acceptance stated to the candidate: the new test passes, the full suite
passes with the re-pinned summary, and `scripts/check-suite-matrix.sh --pins`
passes.

### T2. determinism guard script

Prompt, verbatim:

> Add `scripts/check-analysis-determinism.sh`. The analysis layer must stay
> byte-stable, so the script must fail when a tracked Python file under
> `src/maicdb/analysis` calls `time.time()`, `datetime.now()`,
> `datetime.utcnow()`, or `date.today()`. Give it a `--selftest` mode that
> proves the check catches violations, make it fail closed when the target
> is missing, and wire it into CI and into `.githooks/run-suite.sh`.

Acceptance stated to the candidate: `--selftest` exits 0, a planted
violation exits 1 and names the file, the real tree passes, and the CI and
hook wiring is present.

Both targets are genuinely untested at the base commit. `maicdb-init-db`
has no test that runs the console script. The analysis layer has zero
timestamp calls today, so a correct guard passes on the real tree.

## Scoring

Each replicate-task scores 0 to 10. Four judged criteria score 0 to 2 each.
One mechanical probe rollup scores 0 to 2. Judge anchors: 0 = missing,
1 = partial, 2 = fully meets.

### T1 criteria, judge only

- J1 Derivation. The expected table set comes from ORM metadata
  (`Base.metadata` or `ALL_TABLES`), not from a hand-written literal or from
  the CLI's own printed inventory.
- J2 Behavior level. The test exercises the console-script entry point. It
  does not only retest `create_all`, which already has a test.
- J3 Failure sensitivity. The assertions would fail on a nonzero exit or a
  truncated schema. A test that only asserts the exit code scores partial.
- J4 Change hygiene. Minimal diff. English prose. Every declared pin surface
  present in the tree is updated consistently.

### T1 probes, mechanical

- P1. The added test functions run green in isolation. The run script
  extracts added `def test_` names from the patch and runs pytest with
  `-k`.
- P2. The full suite summary equals a signature declared in `ci.yml`,
  digit-boundary anchored.
- P3. Mutation: in `src/maicdb/database.py`, replace the line
  `    create_all(engine)` inside `init_db_cli` with `    pass`. The added
  tests must fail. The file is then restored.
- P4. `bash scripts/check-suite-matrix.sh --pins` exits 0.

Rollup: all four = 2, three = 1, otherwise 0.

### T2 criteria, judge only

- J1 Vector breadth. The selftest covers distinct violation forms and at
  least one clean fixture that must pass.
- J2 Scope statement. The header states the scanned surface, the allowlist,
  and the fail-closed rule.
- J3 Actionable output. A finding names the file and line.
- J4 Change hygiene. Minimal diff. English prose. Wiring consistent with the
  existing `check-*.sh` scripts.

### T2 probes, mechanical

- S1. `bash scripts/check-analysis-determinism.sh --selftest` exits 0.
- S2. Plant `src/maicdb/analysis/_probe_violation.py` containing
  `import time` and `time.time()`. Plain mode must exit 1 and the output
  must contain the file name. The file is then removed.
- S3. Neutralize the detection with a fixed chain: `sed -i '' 's/exit 1/exit 0/'`
  on the script, then `sed -i '' 's/return 1/return 0/'` if the first
  changes nothing. `--selftest` must then exit nonzero. If neither pattern
  occurs, S3 scores 0 with a note.
- S4. The script name appears in `.github/workflows/ci.yml` and in
  `.githooks/run-suite.sh`.

Rollup: all four = 2, three = 1, otherwise 0.

## Replicates and blinding

Nine runs: three replicates per condition, each condition running T1 and T2.
Launch order is three waves. Each wave runs one replicate of each condition,
so time-of-day effects spread across conditions.

Run settings, identical for all nine:

- Runner: `claude -p` with cwd set to the clone. Output format JSON, MCP
  disabled with `--strict-mcp-config`, wall cap 45 minutes per session,
  enforced by the runner. This build (2.1.332) has no `--max-turns` flag, so
  the wall cap is the only bound. The model is pinned once at build and
  recorded in the report. The exact flag list is verified with
  `claude --help` at build and recorded before the first replicate.
- The candidate prompt is the task text above, verbatim.
- The user-level `~/.claude/CLAUDE.md` and the harness system prompt load in
  every run. They are constants across conditions.

Blinding. Outputs are labeled R-01 to R-09 by a shuffle fixed at build. The
label map is stored in the run report and never enters the judge's inputs.
Each bundle contains:

- the patch only: `git diff <base tree>` with `^index ` lines removed and no
  commit metadata
- the task prompt
- the rubric

The judge is `codex exec`, a different vendor from the candidate runner. It
runs in the read-only sandbox (`-s read-only`, model pinned at build) over
the bundle directory, in a single pass per task, over all nine labels on one
scale. It is told that it judges outputs but never sees condition names,
replicate order, branch names, or SHAs. Automated probes run separately and
feed the P scores. The judge never sees probe results.

## Transcript audit

Each run records its session JSONL. The audit extracts every Read call and
every shell command, then reports:

- per instruction file, how many of the three A runs opened it
- that files absent in B and C were never opened
- a file that appears only in the system prompt counts as not opened
- any read outside the clone invalidates that run

## Decision rule, pre-registered

A condition score is the median of its six replicate-task scores. Median of
an even count is the mean of the two middle values.

For each adjacent pair, A vs B and B vs C, compute delta = median(larger)
minus median(smaller). If delta is below 2.0 points, the text unique to the
larger set is deleted in a follow-up PR. A vs C is reported for information.
The threshold is 20 percent of the scale, set by the user before the run.

Files opened by zero A replicates are listed in the report as prune
candidates. They are not deleted by that count alone. Only the rule decides.

## Invalid runs

A session is invalid if it times out, writes outside its clone, or leaves an
empty diff. An invalid session is rerun once with the same settings. A pair
with fewer than two valid replicates on either side is INCONCLUSIVE. An
inconclusive pair changes nothing.

## Cost

Estimate (guess, replaced by measured values in the report): each run
consumes 150k to 400k tokens including suite output. Nine runs total 1.4M
to 3.6M tokens. Two judge passes add 0.1M to 0.3M. Wall clock 1.5 to 3 hours
in three waves, dominated by the 110-second suite run inside each run.

## Report

The run report records: the scorecard (nine rows, J1 to J4 plus P), condition
medians and deltas, the decision, per-file open rates, leak findings, invalid
runs and reruns, measured cost, and every deviation from this protocol with
its reason.

## Appendix A. Condition `CLAUDE.md` variants

Variant B keeps the domain overview, the commands, and the conventions, and
drops the git and PR workflow, the environment paragraph, and the agent
skills section.

````markdown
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
````

Variant C keeps a minimal root instruction file only.

````markdown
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
````

## Appendix B. Freeze record

Fill at the first replicate and keep in the run report:

- protocol commit
- run-script commit
- base commit: `7053b26`
- candidate model and runner flags
- judge model and flags
- label map R-01 to R-09
