# Zenodo record form values — MAIC-DB v1.2.0 (ADR-0002)

Every field the Zenodo **New version** form shows under Concept DOI
`10.5281/zenodo.23620158`, with the **exact string to enter**. Nothing is
left to judgment at upload time. Field names follow the current Zenodo
deposit form (InvenioRDM). **Any field not in this table: leave it at its
default or inherited value. Do not improvise.**

Title, creators, ORCIDs, license, keywords, and version strings will match
`CITATION.cff` once the Phase-B DOI backfill PR lands after Zenodo
publication (ADR-0002 / ADR-0003). Do **not** press "Get a DOI now" — a
reserved DOI has nowhere to go inside frozen artifacts; record the issued
Version DOI after publishing and run Phase B (`CITATION.cff`, `README.md`,
`README_CN.md`, `tests/test_zenodo_bundle.py`, `tests/test_site_downloads.py`).

## 1. Tag and stage the bundle (after Phase-A PR merges to `main`)

```bash
git checkout main && git pull --ff-only
git tag -a v1.2.0-data -m "MAIC-DB data artifact v1.2.0 (vault freeze data-v1.2 + enriched channel metadata)"
git push origin v1.2.0-data
bash scripts/stage-zenodo-bundle.sh v1.2.0-data
```

Extracts `maicdb.sqlite`, `maicdb.sql`, `load-manifest.json` from the
`v1.2.0-data` tag (never the working tree), adds `record-README.md` as
`README.md`, verifies every file byte-identical, and prints the checksum
table below. Upload the **four files** from `dist/zenodo-1.2.0/`.

## 2. Form values (Zenodo → `10.5281/zenodo.23620159` → "New version")

| Field | Value | Notes |
|---|---|---|
| Resource type | `Dataset` | inherited from v1.0.0 |
| Communities | *(leave empty)* | none curated |
| DOI: does your upload already have a DOI? | `No` | let Zenodo mint a new Version DOI under Concept DOI `10.5281/zenodo.23620158`; do not press "Get a DOI now" |
| Title | `MAIC-DB: Mechanically Activated Ion Channel Database (data artifact v1.2.0)` | mirrors `CITATION.cff` `preferred-citation.title` in Phase B |
| Additional titles | *(leave empty)* | |
| Publication date | *(the publish day — keep the form default if publishing same day)* | Zenodo availability day (distinct from vault freeze date `2026-11-08`) |
| Creators | see table below | humans only (ADR-0003) |
| Description | see exact string below | plain text, paste as one block; select the repo URL and apply the editor's link (chain) button |
| Languages | *(leave empty)* | |
| Licenses and rights | `CC-BY-4.0` for **all four files** | data license only — no MIT anywhere in this record (ADR-0001) |
| Keywords / subjects | `mechanobiology`, `ion-channels`, `bioinformatics`, `database` | mirror `CITATION.cff` keywords verbatim |
| Contributors | *(leave empty)* | Yujie Chen is acknowledged in `README.md` prose (ADR-0003) |
| Publisher | `Zenodo` | required by InvenioRDM |
| Version | `1.2.0` | tag `v1.2.0-data` → version `1.2.0` (ADR-0002) |
| Related identifiers | `https://github.com/Lilong-Dong-Lab/maicdb-code` — scheme `URL` — relation `Is supplemented by` | inherited from v1.0.0 |
| Alternate identifiers | *(keep empty — delete any blank row before Save)* | |
| References | *(leave empty)* | |
| Funding | *(leave empty)* | |
| Access right | `Open` | no embargo, no restrictions |
| Files | `README.md`, `load-manifest.json`, `maicdb.sql`, `maicdb.sqlite` from `dist/zenodo-1.2.0/` | delete old v1.0.0 file entries in the new version draft, upload these 4 files, all Open, all CC-BY-4.0 |

### Creators (exactly two, in this order)

| # | Family name | Given name | Display | Affiliation | Identifier |
|---|---|---|---|---|---|
| 1 | `Dong` | `Lilong` | Dong, Lilong | *(none)* | ORCID `0000-0002-9519-3495` |
| 2 | `Li` | `Taiheng` | Li, Taiheng | *(none)* | ORCID `0009-0003-3806-9441` |

### Description (exact string)

```
MAIC-DB (Mechanically Activated Ion Channel Database) is a curated database
of biophysical and bioactivity measurements on mechanically activated ion
channels, spanning 12 channel families (PIEZO1, PIEZO2, TRPV4, ASIC, MscS,
MscL, OSCA, TMC, TRESK, TRAAK, TREK-1, TREK-2). Version 1.2.0 contains 1125
curated measurement rows from vault freeze data-v1.2 (2026-11-08) plus
enriched canonical protein names, gating mechanisms, and channel summaries;
every row carries a full evidence chain (verbatim source quote, location,
confidence rating). The database ships as a plain SQLite file with a
byte-stable SQL dump and the load manifest. Data license: CC-BY-4.0. Schema,
deterministic loader, and query tooling:
https://github.com/Lilong-Dong-Lab/maicdb-code
```

## 3. Checksums (cross-check after upload)

Compare against the checksums Zenodo shows per file after upload
(`bash scripts/stage-zenodo-bundle.sh v1.2.0-data` re-verifies these exact
bytes from tag `v1.2.0-data` and `HEAD`):

| File | Bytes | SHA256 | MD5 |
|---|---|---|---|
| `README.md` | 3746 | `8f0fc857764dd0dc3ada127b151ee23f446bb60459dacc6511acb309735fc9ce` | `ddaa71d1504bf69c4fee875863f3f681` |
| `load-manifest.json` | 1358 | `8fc8a71890790aa3f1574d802e8ef613c6cfeaccdcd2f79150c89c652bcf8eb2` | `f54badcd518d9874c3b287ad1eec4a4f` |
| `maicdb.sql` | 2253438 | `ea17a5dba1803a8259137357901f5c97ede425c0e62fffbbd2f9e7d23e0ee317` | `5a44c8c4a62d4e000c9a1b929a7e0bc6` |
| `maicdb.sqlite` | 3231744 | `60f7425374322978a3bf216b6aa656174def6280e9851ed8c5f7ed673890647b` | `825aa8b7c50a7d5592a261a34b9bda5e` |

## 4. Post-publish Phase-B DOI backfill

After publishing the `1.2.0` Zenodo record and recording the new Version DOI
`10.5281/zenodo.<NEW_ID>`:

1. Update `CITATION.cff` (`preferred-citation.title`, `preferred-citation.version: "1.2.0"`,
   `preferred-citation.date-released`, `preferred-citation.doi: 10.5281/zenodo.<NEW_ID>`).
2. Update `README.md` and `README_CN.md` Releases Version DOI bullets (Concept DOI
   `10.5281/zenodo.23620158` stays unchanged) and dataset count badges if applicable.
3. Point `tests/test_zenodo_bundle.py` (`TAG = "v1.2.0-data"`, `DOC_DIR = ... / "v1.2.0"`,
   `VERSION_DOI = "10.5281/zenodo.<NEW_ID>"`) and `tests/test_site_downloads.py`
   (`test_downloads_doi_license_identifiers_from_citation_sources`) at `v1.2.0` / `<NEW_ID>`.
4. Rebuild and deploy the site so `/downloads/` links the updated `CITATION.cff` and `db/` artifacts.
