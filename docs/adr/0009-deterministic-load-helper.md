# Deterministic load helper for the analysis layer

The analysis layer's row loads hand-rolled the same shape: open a
connection, execute a `sqlalchemy.text` SELECT, iterate `.mappings()`,
and build rows — with the ordering clause (`ORDER BY maicdb_id`)
restated inside each SQL string. Six modules carried that pattern
(audit, census, harmonization, mimic, site_payloads, trends); the
ordering/determinism contract lived scattered across strings, so nothing
in the code named it. A second duplication sat next to it: the Pa
pivot's decimals lived in `units.py`'s private tables and were restated
by hand in `biophysics.py`. Decided 2026-12-08 (architecture-review candidate 5;
design grilling of 2026-12-08). The constants half is one commit of the
same PR: `PA_PER_MMHG` and `KPA_PER_MMHG` are public literals in
`maicdb.analysis.units` (the only places each decimal is written;
`KPA_PER_MMHG * 1000` does not reproduce `PA_PER_MMHG` bit-identically,
so neither constant derives from the other — the relation is
tolerance-tested in `tests/test_analysis_units.py`), and biophysics
re-exports the kPa face.

## Considered Options

- **One mechanics-only helper (chosen)** —
  `src/maicdb/analysis/loading.py`'s `load_rows(engine, sql, *,
  order_by, row_type=None)` opens the connection, executes, appends
  ` ORDER BY {order_by}`, and returns plain dicts (or frozen dataclasses
  when `row_type` fits: every field present — a missing column raises,
  naming it; extra columns ignored). `order_by` is required with no
  default: a nondeterministic load is a visible argument. Import
  direction: analysis modules → loading.py → sqlalchemy only, never the
  reverse. Five modules adopt: trends, mimic, site_payloads (the
  `audit_payload` SELECT * row-load), census (`_records` only), audit
  (both loaders). Modules with derived/semantic fields keep their
  caller-side builders (trends' `parameters` frozenset, mimic's
  `field_value` coalescing) over dict transport.
- **Per-module declarative column spec** — rejected: it re-enumerates
  schema columns the `SELECT *` sites get for free, and every schema
  change would touch the spec lists.
- **A converting loader** — rejected: it violates the semantics split
  settled for candidate 2 (harmonization owns conversions, exclusions,
  and the as-recorded pair); the helper stays mechanics-only.
- **Per-SQL-string ORDER BY (status quo)** — rejected: the contract
  stays scattered; a module can drop the clause and nothing errors.

## Consequences

- **Adoption shape.** Audit's both loaders go `row_type=None` (dict
  transport, module keeps its construction/keying loop): `RecordMeta`
  does not carry `maicdb_id` (the key lives only in the SQL alias), so
  `row_type=RecordMeta` would drop the dict key, and adding the field
  would change a public dataclass for no consumer need. `load_families`
  keys on `id` the same way. Census adopts only the `_records`
  SELECT * row-load; its `scalar_one()`/`.one()` single-value reads and
  small projections stay hand-rolled. site_payloads' `data_freeze_tag`
  is a single-value read (exempt) and its `ck` lookup-map projection
  has no ORDER BY contract (stays hand-rolled, one-line reason at the
  site). query.py and harmonization internals are out of scope for v1.
- **Callers pass clause-free SELECTs.** The migrated SQL strings lost
  their ORDER BY suffix and any trailing semicolon — the helper appends
  the clause, and a duplicated ORDER BY or mid-statement semicolon is a
  loud SQL error, not silent drift.
- **Future analysis row-loads go through loading.py.** Single-value
  `scalar_one()`/`.one()` reads are exempt — they are not row loads.
  Any site that does not fit the plain-SELECT shape stays hand-rolled
  with a one-line reason.
- **Vocabulary.** Load helper and Deterministic order are defined in
  the module docstring (candidate-4 pattern — no GLOSSARY.md;
  ADR-0008's precedent).
- **Byte-identity proof.** `scripts/ab-public-surface.sh` compares the
  public analysis entry points' JSON dumps base-vs-head on the frozen
  artifact; the migrated loaders' outputs are unchanged, and the new
  public constants do not appear in any payload (the script snapshots
  outputs, not names).
