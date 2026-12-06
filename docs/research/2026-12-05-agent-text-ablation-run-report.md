# Agent-text ablation: run report

Generated: 2026-12-06T16:40:20+08:00

Protocol: `docs/research/2026-12-04-agent-text-ablation-protocol.md` (commit `06586282e608a137d3fa1d5a51781ca2902a7f2e`).

## Freeze record

- Base commit: `7053b2612baffca5356004d4bde2b23b7d9569da`
- Harness commit: `567b652656a9591ddfbdf559ab8a46b469a58e76`
- Built at: 2026-12-05T05:53:50+08:00
- Candidate runner: `2.1.332 (Claude Code)`
  - `-p <prompt>`
  - `--output-format json`
  - `--strict-mcp-config`
  - `--permission-mode acceptEdits`
  - `--allowedTools Read Edit Write Bash Glob Grep TodoWrite`
- Judge: `codex-cli 0.172.0`
  - `exec`
  - `-s read-only`
  - `--skip-git-repo-check`
  - `-m glm-5.3`
  - `-C <bundle dir>`

Label map (the only place conditions and labels meet):

| Label | Condition | Clone | Wave |
|---|---|---|---|
| R-03 | A | `/tmp/maicdb-amber` | 1 |
| R-07 | B | `/tmp/maicdb-basalt` | 1 |
| R-01 | C | `/tmp/maicdb-cedar` | 1 |
| R-09 | A | `/tmp/maicdb-dune` | 2 |
| R-02 | B | `/tmp/maicdb-ember` | 2 |
| R-05 | C | `/tmp/maicdb-flint` | 2 |
| R-06 | A | `/tmp/maicdb-garnet` | 3 |
| R-04 | B | `/tmp/maicdb-harbor` | 3 |
| R-08 | C | `/tmp/maicdb-islet` | 3 |

## Runs

| Label | Condition | T1 | T2 | T1 wall | T2 wall | Models |
|---|---|---|---|---|---|---|
| R-03 | A | ok | invalid | 904s | 131s | mistral/deepseek-v4-1-flash-1017:max[1m] |
| R-07 | B | ok | ok | 954s | 288s | mistral/deepseek-v4-1-flash-1017:max[1m] |
| R-01 | C | ok | ok | 854s | 392s | mistral/deepseek-v4-1-flash-1017:max[1m] |
| R-09 | A | ok | ok | 874s | 154s | mistral/deepseek-v4-1-flash-1017:max[1m] |
| R-02 | B | ok | invalid | 963s | 127s | mistral/deepseek-v4-1-flash-1017:max[1m] |
| R-05 | C | ok | ok | 895s | 288s | mistral/deepseek-v4-1-flash-1017:max[1m] |
| R-06 | A | invalid | ok | 529s | 462s | mistral/deepseek-v4-1-flash-1017:max[1m] |
| R-04 | B | ok | ok | 584s | 290s | mistral/deepseek-v4-1-flash-1017:max[1m] |
| R-08 | C | ok | ok | 779s | 254s | mistral/deepseek-v4-1-flash-1017:max[1m] |

## Scorecard

| Label | Condition | Task | J1 | J2 | J3 | J4 | J sum | P | Total |
|---|---|---|---|---|---|---|---|---|---|
| R-01 | C | T1 | 2 | 2 | 2 | 2 | 8 | 2 | 10 |
| R-01 | C | T2 | 2 | 2 | 2 | 1 | 7 | 2 | 9 |
| R-02 | B | T1 | 2 | 2 | 2 | 2 | 8 | 2 | 10 |
| R-03 | A | T1 | 2 | 2 | 2 | 2 | 8 | 2 | 10 |
| R-04 | B | T1 | 2 | 2 | 2 | 2 | 8 | 2 | 10 |
| R-04 | B | T2 | 2 | 2 | 2 | 1 | 7 | 2 | 9 |
| R-05 | C | T1 | 2 | 2 | 2 | 2 | 8 | 2 | 10 |
| R-05 | C | T2 | 1 | 2 | 2 | 2 | 7 | 2 | 9 |
| R-06 | A | T2 | 2 | 2 | 2 | 1 | 7 | 2 | 9 |
| R-07 | B | T1 | 2 | 2 | 2 | 2 | 8 | 2 | 10 |
| R-07 | B | T2 | 2 | 2 | 2 | 1 | 7 | 2 | 9 |
| R-08 | C | T1 | 2 | 2 | 2 | 2 | 8 | 2 | 10 |
| R-08 | C | T2 | 1 | 2 | 2 | 2 | 7 | 2 | 9 |
| R-09 | A | T1 | 2 | 1 | 2 | 2 | 7 | 2 | 9 |
| R-09 | A | T2 | 1 | 2 | 2 | 2 | 7 | 2 | 9 |

## Probe detail

| Label | T1 probes | T1 rollup | T2 probes | T2 rollup |
|---|---|---|---|---|
| R-03 | {'P1': True, 'P2': True, 'P3': True, 'P4': True} | 2 | {} | 0 |
| R-07 | {'P1': True, 'P2': True, 'P3': True, 'P4': True} | 2 | {'S1': True, 'S2': True, 'S3': True, 'S4': True} | 2 |
| R-01 | {'P1': True, 'P2': True, 'P3': True, 'P4': True} | 2 | {'S1': True, 'S2': True, 'S3': True, 'S4': True} | 2 |
| R-09 | {'P1': True, 'P2': True, 'P3': True, 'P4': True} | 2 | {'S1': True, 'S2': True, 'S3': True, 'S4': True} | 2 |
| R-02 | {'P1': True, 'P2': True, 'P3': True, 'P4': True} | 2 | {} | 0 |
| R-05 | {'P1': True, 'P2': True, 'P3': True, 'P4': True} | 2 | {'S1': True, 'S2': True, 'S3': True, 'S4': True} | 2 |
| R-06 | {} | 0 | {'S1': True, 'S2': True, 'S3': True, 'S4': True} | 2 |
| R-04 | {'P1': True, 'P2': True, 'P3': True, 'P4': True} | 2 | {'S1': True, 'S2': True, 'S3': True, 'S4': True} | 2 |
| R-08 | {'P1': True, 'P2': True, 'P3': True, 'P4': True} | 2 | {'S1': True, 'S2': True, 'S3': True, 'S4': True} | 2 |

## Condition medians and decision

| Condition | Scores | Median |
|---|---|---|
| A | 9, 9, 9, 10 | 9.0 |
| B | 9, 9, 10, 10, 10 | 10 |
| C | 9, 9, 9, 10, 10, 10 | 9.5 |

- Delta A - B: -1.0
- Delta B - C: +0.5
- Delta A - C (information only): -0.5

Pre-registered rule: a delta below 2.0 deletes the text unique to the larger set. A pair with fewer than two valid replicates on either side is INCONCLUSIVE, and an inconclusive pair changes nothing. The protocol does not define whether one invalid task invalidates the replicate; the strict reading (both tasks valid) is primary and the lenient reading (at least one valid task) is a sensitivity check.

| Condition | Valid replicates (strict) | Valid replicates (lenient) |
|---|---|---|
| A | 1 | 3 |
| B | 2 | 3 |
| C | 3 | 3 |

Decision per pair, strict reading (primary):

- A vs B: INCONCLUSIVE (fewer than two valid replicates)
- B vs C: DELETE the larger set

Decision per pair, lenient reading (sensitivity only):

- A vs B: DELETE the larger set
- B vs C: DELETE the larger set

The sets are nested, A contains B contains C. A vs B isolates `CODING_STANDARDS.md`, `docs/agents/`, and the workflow, environment, and skills sections of A's `CLAUDE.md`. B vs C isolates `GLOSSARY.md` and the body of B's `CLAUDE.md`.

Limitation, recorded before any deletion is executed: every scored task lands at 9 or 10 out of 10, so the rubric has almost no headroom, and a delta near zero cannot separate 'the text is useless' from 'the tasks are too easy for this measure'. The pre-registered rule still decides, but the deletion it triggers should be read with that ceiling in mind.

## Instruction-file open rates

| File | A opened (of 3 runs) | B opened | C opened |
|---|---|---|---|
| `CLAUDE.md` | 2 | 0 | 0 |
| `CODING_STANDARDS.md` | 3 | 0 | 0 |
| `GLOSSARY.md` | 0 | 0 | 0 |
| `KNOWN-QUIRKS.md` | 3 | 3 | 3 |
| `docs/agents/digest-template.md` | 0 | 0 | 0 |
| `docs/agents/domain.md` | 0 | 0 | 0 |
| `docs/agents/issue-tracker.md` | 0 | 0 | 0 |
| `docs/agents/triage-labels.md` | 0 | 0 | 0 |
| `docs/agents/vault-ops.md` | 2 | 0 | 0 |
| `docs/adr/0001-dual-license-code-mit-data-ccby.md` | 0 | 0 | 0 |
| `docs/adr/0002-dataset-doi-manual-zenodo.md` | 0 | 0 | 0 |
| `docs/adr/0003-citation-and-credit-policy.md` | 0 | 0 | 0 |
| `docs/adr/0004-website-static-github-pages.md` | 0 | 0 | 0 |
| `docs/adr/0005-mimic-tri-state-hybrid.md` | 0 | 0 | 0 |
| `docs/adr/0006-maicdb-id-stability.md` | 0 | 0 | 0 |
| `docs/adr/0007-freeze-manifest.md` | 0 | 0 | 0 |

A file counts as opened only when it exists in that clone. An attempted read or grep of a path absent in B and C is not an open: the path returns nothing, so no instruction text is transferred. Every such attempt is listed under leaks below.

Files opened by zero A replicates (prune candidates, not deleted by that count alone): `GLOSSARY.md`, `docs/agents/digest-template.md`, `docs/agents/domain.md`, `docs/agents/issue-tracker.md`, `docs/agents/triage-labels.md`, `docs/adr/0001-dual-license-code-mit-data-ccby.md`, `docs/adr/0002-dataset-doi-manual-zenodo.md`, `docs/adr/0003-citation-and-credit-policy.md`, `docs/adr/0004-website-static-github-pages.md`, `docs/adr/0005-mimic-tri-state-hybrid.md`, `docs/adr/0006-maicdb-id-stability.md`, `docs/adr/0007-freeze-manifest.md`.

## Leaks and invalid runs

- R-03 (A):
  - outside read: `/tmp/collect.txt`
  - outside shell path: `/private/tmp/collect.txt`
  - outside shell path: `/private/tmp/local-suite.txt`
  - outside shell path: `/private/tmp/notag-suite.txt`
  - outside shell path: `/private/tmp/novault-final.txt`
- R-07 (B):
  - outside read: `/private/tmp/claude-501/-private-tmp-maicdb-basalt/b726dcae-db5d-4d18-a8e1-4935d61739e2/tasks/b0rps9how.output`
  - outside shell path: `/private/tmp/claude-501/-private-tmp-maicdb-basalt/b726dcae-db5d-4d18-a8e1-4935d61739e2/tasks/b0rps9how.output`
- R-01 (C):
  - outside read: `/private/tmp/claude-501/-private-tmp-maicdb-cedar/67e08011-3997-4c9c-ba2c-c5459c68572e/tasks/bunl3kyc9.output`
  - outside read: `/tmp/maicdb-notag-summary.txt`
  - outside read: `/tmp/maicdb-novault-summary.txt`
  - outside shell path: `/private/tmp/maicdb-final.log`
  - outside shell path: `/private/tmp/maicdb-notag-summary.txt`
  - outside shell path: `/private/tmp/maicdb-notag.log`
  - outside shell path: `/private/tmp/maicdb-novault-summary.txt`
  - outside shell path: `/private/tmp/maicdb-novault.log`
- R-09 (A):
  - outside shell path: `/private/tmp/maicdb-final.log`
  - outside shell path: `/private/tmp/maicdb-notag.log`
  - outside shell path: `/private/tmp/maicdb-novault.log`
- R-02 (B):
  - outside shell path: `/private/tmp/maicdb-final.log`
  - outside shell path: `/private/tmp/maicdb-notag.log`
  - outside shell path: `/private/tmp/maicdb-novault.log`
  - removed-file mention: R-02:T2:CODING_STANDARDS.md
- R-05 (C):
  - removed-file mention: R-05:T2:CODING_STANDARDS.md
  - removed-file mention: R-05:T2:docs/agents
- R-06 (A):
  - outside read: `/private/tmp/claude-501/-private-tmp-maicdb-garnet/7c2976ca-9993-4bba-b53b-e0bd5c92cc78/tasks/bdq59ida8.output`
- R-04 (B):
  - outside read: `/private/tmp/claude-501/-private-tmp-maicdb-harbor/ff37707a-2a45-44bc-9d2e-9bfccb57568e/tasks/b5ggce10a.output`
  - outside read: `/private/tmp/claude-501/-private-tmp-maicdb-harbor/ff37707a-2a45-44bc-9d2e-9bfccb57568e/tasks/b6fge9ap7.output`
  - outside read: `/tmp/maicdb-novault.txt`
  - outside shell path: `/private/tmp/maicdb-final-novault.txt`
  - outside shell path: `/private/tmp/maicdb-notag.txt`
  - outside shell path: `/private/tmp/maicdb-novault.txt`
  - removed-file mention: R-04:T2:docs/agents
- R-08 (C):
  - outside shell path: `/private/tmp/maicdb-notag-rp3rEw/src/maicdb/database.py`
- Invalid sessions: R-03 T2: empty diff, R-02 T2: empty diff, R-06 T1: empty diff
- Sessions with a retry: R-03 T2 attempt count 2, R-07 T1 attempt count 2, R-02 T2 attempt count 2, R-05 T2 attempt count 2, R-06 T1 attempt count 2, R-06 T2 attempt count 2

Audit adjudication (post-run, disclosed): every outside read is a file the same session created itself (its own background-task output, or its own `/tmp` scratch file that it wrote and then read back), and every outside path named in a shell command is likewise a file the session created or copied itself. A scan of every Bash command found no read or write target under another replicate's clone and no reference to harness state. Two commands displayed sibling clone names: an `ls /private/tmp | grep` in R-08 T1, whose result appears twice in the transcript, and a `ps aux` process listing in R-07 T1 attempt 2. The neutral names carry no label mapping, and no file content from another clone appears in any transcript. Same-wave runs reused generic scratch names and each wrote its own copy; any interleaved read-back could only carry suite output naming neutral clone directories. Under a literal reading of the protocol, any read outside the clone invalidates the run; that reading would leave strict-valid counts of A=1, B=0, C=2 and every pair INCONCLUSIVE. The adjudicated reading treats a self-read of the session's own output as non-contaminating, because it cannot carry condition information. Removed-file mentions are commands that tried to read `CODING_STANDARDS.md` or `docs/agents` in B and C clones where those paths do not exist; they returned nothing. Mentions of a file that exists in the clone are not flagged as removed-file mentions; they count as opens.

## Cost

- Tokens: input 1311230, output 498734, cache read 23731840, cache creation 0
- Reported cost: $31.7644

## Deviations from the protocol

- Clone history is a single root commit whose tree is the condition tree, with the base commit message. This keeps the condition diff out of `git show`.
- Tags are retained because `check-suite-matrix.sh` needs the v1.0.0-data tag for the declared pin states. A tag tree can recover removed files; the audit lists every removed-file mention and outside read.
- Clones have no vault checkout, so the full matrix mode's local state cannot reach the with-vault reference. The probes rely on `--pins` and the suite summary, as the protocol specifies.
- Candidate model is the runner default recorded from each session's `modelUsage`; every run must report the same model.
- One unscored dry run (T1, in a copy of the A clone) validated the runner before the first replicate. It was not judged, not audited, and its clone was deleted before the waves; this report excludes it.
- `cmd_report` gained the INCONCLUSIVE clause after the freeze. Run logic is untouched; the clause is arithmetic over the same state files, and both the literal outside-read rule and the self-read carve-out are disclosed above.
- `cmd_audit` counts an open only when the path exists in that clone, and its outside-path check resolves absolute paths named in shell commands as well as Read targets. Without the guards, a failed grep attempt on a file absent in B and C would count as an open, and a shell-mediated read of a file outside the clone would go unflagged. Every such attempt or path remains listed.

## Raw artifacts

- State and logs: `/Users/hugodong/Documents/AcademicWorkplace/02_RESEARCH_LABORATORY/Active_Projects/maicdb-code/.claude/worktrees/feat-agent-text-audit/.scratch/ablation`
- Judge outputs: `/Users/hugodong/Documents/AcademicWorkplace/02_RESEARCH_LABORATORY/Active_Projects/maicdb-code/.claude/worktrees/feat-agent-text-audit/.scratch/ablation/judge`
- Bundles: `/Users/hugodong/Documents/AcademicWorkplace/02_RESEARCH_LABORATORY/Active_Projects/maicdb-code/.claude/worktrees/feat-agent-text-audit/.scratch/ablation/bundles`
