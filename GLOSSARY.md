# MAIC-DB (maicdb-code)

The executable-schema and tooling repo for the Mechanically Activated Ion
Channel Database: formal schema, loader, query library, and the published
data artifacts. Its companion **vault** repo is the curation authority.

## Language

**Vault**:
The private companion repo (`Lilong-Dong-Lab/Project_DataBase_MAICDB`) that
is the curation and data authority: frozen corpus, scrape archives, project
records. It stays private even when this repo goes public.
_Avoid_: database repo, project repo

**Data artifact**:
The frozen, published file set built from a frozen corpus — `maicdb.sqlite`,
`maicdb.sql`, `load-manifest.json`. The citable object behind the dataset
DOI.
_Avoid_: database (ambiguous with the schema/code), dataset release

**Data release**:
A frozen corpus version published as a data artifact, named by a
`vX.Y.Z-data` tag in this repo and mirrored as a Zenodo dataset version
(e.g. `v1.0.0-data` → Zenodo version 1.0.0). The release unit of the data
axis; moves independently of the code version.
_Avoid_: release (ambiguous with code releases), drop

**Code version**:
The semver of the `maicdb` package in `pyproject.toml` — schema, loader,
query tooling. Moves independently of data releases.
_Avoid_: schema version (that is `schema_version` inside a data artifact)

**Concept DOI**:
The Zenodo DOI that always resolves to the latest data release. Cite this
for "MAIC-DB" generically.
_Avoid_: umbrella DOI, master DOI

**Version DOI**:
The Zenodo DOI pinned to one data release version. Cite this to make an
analysis reproducible against exact data.
_Avoid_: record DOI, per-release DOI

**Channel**:
The browsing and citation unit of the database — one mechanically activated
ion channel entity (12 in v1.0.0), named by its gene symbol and carrying
organism, UniProt accession, family, and ortholog group.
_Avoid_: gene (a gene symbol names a channel; it is not a separate entity)

**Family**:
The grouping of channels — 7 in v1.0.0 (e.g. PIEZO, K2P) — recorded as the
`family` attribute of a channel.
_Avoid_: channel family (older docs said "12 channel families"; that phrase
counted channels, not families)

**Gene symbol**:
The human-readable name of a channel (e.g. PIEZO1, TREK-1) — an identifying
attribute of a channel, not a standalone entity.
_Avoid_: gene (when it implies a separate table, page, or count axis)

**Census**:
A counted property of the frozen corpus, derived deterministically from a
data artifact — raw SQL over `maicdb.sqlite`, or a composition of the
analysis loaders. Census values live in one generated snapshot
(`tests/census_snapshot.json`, keyed by freeze tag); tests recompute and
compare against it.
_Avoid_: stat, expected value

**Evidence item**:
A separately published statement about a database subject, together with
its source, quoted passage, location, evidence type, confidence, and
curator note. It is the reusable unit of provenance and review.
_Avoid_: evidence object, provenance row

**Evidence subject**:
The biophysics experiment, bioactivity row, or unmapped measurement supported
by an Evidence item. The link is many-to-many, so one item can support multiple
subjects and one subject can cite multiple items.
_Avoid_: evidence owner, parent row

**Compound-channel relationship**:
The authoritative row for a compound-channel pair, recording semantic role,
direction, assay context, concentration-response semantics, and disclosure.
Legacy `compound.compound_type` is a compatibility and migration signal, not
the relationship authority.
_Avoid_: compound role (that is the legacy scalar on `compound`)

**Pin**:
A frozen expected value a test asserts — the test-side record of a census
value at a freeze. Generated pins cite the snapshot and the generator
(`maicdb-census`); transcribed pins (scalar floats, accession ids) carry a
docstring derivation trail per `CODING_STANDARDS.md` §6.
_Avoid_: fixture number, snapshot (that is the file, not the value)

**Canonical external link**:
The authoritative external entry URL deterministically generated from a
resource, identifier, and the project's resource URL registry; persisted as
the artifact `url`. It is not a real-time availability guarantee.
_Avoid_: external link (ambiguous with the rendered HTML anchor), live link
