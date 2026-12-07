# Capability gating: detection-only environment grades

The suite's vault gating was hand-rolled in `tests/test_loader.py`: path
probes, the READ-based readability probe (quirk 8, 2026-11-06), and a
channel-dir census — and every future consumer (matrix script, loader
CLIs, tooling) would have re-rolled its own variant. Three forces shaped
the design. First, the 2026-11-03 incident: a present-but-mangled vault
silently skipped every vault test for ~24h behind a green suite, because
gating conflated presence with intactness; the red guard for that state
was itself hand-rolled prose in one test file. Second, the suite matrix
(`scripts/check-suite-matrix.sh`) derives its pinned signatures by
execution per command (`MAICDB_VAULT=/nonexistent`), so environment
reads must be live — any cache poisons pins. Third, detection and policy
kept splitting across callers with nothing in the repo saying which is
which. Decided 2026-12-07 (architecture-review candidate 4; design
grilling of 2026-12-04).

## Considered Options

- **Detection-only capability module on the vault seam (chosen)** —
  `src/maicdb/capabilities.py` grades the environment (`found`,
  `readable`, `git_repo`, `manifest_ok`, `channel_dirs_ok`,
  `tag_present`) and derives a convenience label; callers keep policy
  (skip, fail loudly, proceed). Probes compose the existing seam only
  (`resolve_vault`, `FrozenVault.readable`, `has_channel_dirs`,
  `load_freeze_manifest`) plus quiet `git rev-parse` subprocesses;
  the import direction is `capabilities.py` → `vault.py`, never the
  reverse. Live reads, no cache, stateless.
- **Gate tests on the derived label** — rejected: skipping on
  `suite_state != local` would re-introduce the 2026-11-03 class (a
  present-but-mangled vault is `broken`, and a skip hides it). The skip
  gate stays the PRESENCE pair (`found` + `readable`); mangled vaults
  run and go red.
- **Policy inside the module** (skip or raise on findings) — rejected:
  detection and policy change on different cadences; a module that both
  reports and decides forces one policy onto every consumer.
- **StrEnum labels or `enums.py` members** — rejected:
  `src/maicdb/enums.py` is the DB-vocabulary authority (a different
  concern), and the four labels are plain module constants speaking
  exactly what the matrix and the ci.yml pins say.

## Consequences

**Precedence (normative; first match wins).**

```text
1  path absent / not a dir        -> novault
2  present, readable() False      -> broken   (quirk-8 TCC/open probe)
3  readable, not a git repo       -> broken   (rev-parse --git-dir fails)
4  manifest unloadable            -> broken   (code-side contract problem)
5  channel dirs incomplete        -> broken   (2026-11-03 mangled signature)
6  manifest/tag not resolvable    -> notag    (refs/tags/<tag> missing)
7  otherwise                      -> local
```

**Grading.** Probes run in precedence order behind their physical
precondition (a path must exist before a README can be opened; a tree
must be readable before `data/` can be listed; a repository is needed
before a tag can resolve); a probe that does not run grades False. An
unprobed False means "cannot currently provide", not "probed and
failed" — `reasons` (one sentence per failed check, in precedence
order, empty exactly for `local`) distinguishes the two. The freeze
manifest is code-side and loads whenever a vault path exists at all.
Tag source: explicit `tag=` wins, else the manifest's `freeze_tag`,
else None. Any state matching no pinned configuration is `broken`.

**broken is red, never a skip.** The four labels are the configurations
the suite is validated against; `broken` deliberately has no green pin.
The mangled-red guard
(`test_vault_checkout_mangled_goes_red_not_silent_skip`) stays in
place, now backed by a graded observation instead of a private probe —
this closes the 2026-11-03 silent-skip class at the module boundary
rather than by convention.

**Vocabulary.** Capability and Suite state are the adopted terms
(drafted in the 2026-12-04 design session as GLOSSARY.md edits that
never landed — PR #113 deleted the file before they were committed,
so the module docstring is their first committed home); the labels
are what `scripts/check-suite-matrix.sh`, the ci.yml pins, and the
test names speak. `python -m maicdb.capabilities` prints one line
`<suite_state> <json>` with stable, additive-only keys.

**Migration.** `tests/test_loader.py`'s hand-rolled gating is re-pointed
at the `tests/conftest.py` helper built on `capabilities()`; the skipif
reason and the runtime skip prose stay byte-identical (the pins depend
on counts and reasons), and suite counts move only by the new
capability tests — signatures re-derive by execution
(`scripts/derive-pins-clean.sh`), never by arithmetic.
