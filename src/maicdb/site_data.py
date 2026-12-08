"""Site data layer: one seam from the opened engine to the site's JSON
artifacts (ADR-0010, architecture-review candidate 6).

Vocabulary:

- **Site data layer**: the seam that reads the artifact through the ORM
  census, ``maicdb.query``'s channel and bioactivity cards, the
  verbatim parameter ``export`` JSON and ``maicdb.analysis``'s track
  payloads, and writes the JSON artifacts under ``<data_dir>``
  (``index.json``, ``channels/<slug>.json``, ``parameters/<name>.json``,
  ``analysis/<track>.json``, ``search-index.json``).
- **Render layer**: site/build.py's half. It turns those JSON artifacts
  into HTML in both locales. Pages read the JSON files, never the DB
  (spec §1 "thin consumer").

One public entry point: ``build_data_layer(engine, data_dir)``. The
engine arrives opened (analysis-layer convention): the caller owns
``open_readonly``, so the read-only contract stays visible at the call
site. Returns the written paths in write order; ``build()`` extends
that list with the render layer's paths and returns the combination.

Byte-stable contract: same artifact + same code produces byte-identical
JSON (``sort_keys`` + ``indent=2``, no timestamps), mirroring the
loader/export byte-stability rules. ``loading.load_rows`` is not
adopted here (the exemption is recorded in ADR-0010).
"""

import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.engine import Engine

from maicdb.analysis.site_payloads import (
    analysis_payloads,
    channel_mimic_blocks,
)
from maicdb.models import Bioactivity, BiophysicsExperiment, Channel, Publication, UnmappedMeasurement
from maicdb.query import (
    PARAMETERS,
    bioactivity_card,
    channel_card,
    export,
)


def _slugify(gene_symbol: str) -> str:
    """URL slug: lowercase gene symbol, hyphens kept (TREK-1 → trek-1)."""
    return gene_symbol.lower()


def _dump(path: Path, payload: object) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def build_data_layer(engine: Engine, data_dir: Path) -> list[Path]:
    """Emit the data layer's JSON artifacts; returns the written paths
    in build order."""
    channels_dir = data_dir / "channels"
    channels_dir.mkdir(parents=True, exist_ok=True)

    with engine.connect() as conn:
        genes = list(
            conn.scalars(select(Channel.gene_symbol).order_by(Channel.gene_symbol))
        )
        # gene_symbol → channel id, the MIMIC badge join key (P7). The
        # analysis module keys blocks by channel id; cards are keyed by
        # gene symbol.
        gene_ids = dict(
            conn.execute(select(Channel.gene_symbol, Channel.id)).all()
        )
        # Home-scale census (SQL, never transcribed — ticket #38): one
        # measurement = one row across the three fact tables; the
        # publications count is the normalized citation table itself.
        # The unmapped share rides along for the downloads disclosure
        # (M3-T6): 16 archived rows mapped to no registered parameter
        # block, disclosed by count with no page of their own (Q11).
        fact_counts = {
            model: conn.scalar(select(func.count()).select_from(model))
            for model in (BiophysicsExperiment, Bioactivity, UnmappedMeasurement)
        }
        totals = {
            "n_measurements": sum(fact_counts.values()),
            "n_unmapped": fact_counts[UnmappedMeasurement],
            "n_channels": len(genes),
            "n_families": conn.scalar(
                select(func.count()).select_from(
                    select(Channel.family).distinct().subquery()
                )
            ),
            "n_publications": conn.scalar(
                select(func.count()).select_from(Publication)
            ),
        }
        # Qualitative as-reported-only rows: every registered parameter
        # column NULL (the caliber spec §4 found — 12 rows repo-wide,
        # belonging to no parameter block). The predicate is derived from
        # the PARAMETERS registry, never hand-copied, so a registry change
        # can't silently strand a column.
        qualitative_value_cols = [
            getattr(BiophysicsExperiment, spec.column) for spec in PARAMETERS.values()
        ]
        qualitative_by_gene = dict(
            conn.execute(
                select(Channel.gene_symbol, func.count())
                .join_from(
                    Channel,
                    BiophysicsExperiment,
                    BiophysicsExperiment.channel_id == Channel.id,
                )
                .where(*(c.is_(None) for c in qualitative_value_cols))
                .group_by(Channel.gene_symbol)
            ).all()
        )

    written: list[Path] = []
    families: dict[str, dict] = {}
    search_entries: list[dict] = []
    # MIMIC badge blocks, computed once (P2's scoring engine behind P7's
    # per-channel field-level aggregation — site_payloads docstring).
    mimic_blocks = channel_mimic_blocks(engine)
    for gene in genes:
        card = channel_card(engine, gene)
        # Bioactivity rides the same payload where data exists (spec Q11 —
        # 9 channels; a zero-row gene carries no block, unlike the 16
        # parameter blocks, which are never hidden). PIEZO1's block keeps
        # the §6.7 disclosure the library attaches — the wording follows
        # the evidence itself.
        bioactivity = bioactivity_card(engine, gene)
        if bioactivity["n_rows"]:
            card["bioactivity"] = bioactivity
        # MIMIC badge (spec §8): every channel with ≥1 experiment gets
        # the block; channels with none render no badge (no lie).
        mimic = mimic_blocks.get(gene_ids.get(gene))
        if mimic is not None:
            card["mimic"] = mimic
        identity = card["gene"]
        path = channels_dir / f"{_slugify(gene)}.json"
        _dump(path, card)
        written.append(path)

        slug = _slugify(gene)
        # Aggregate the browse index (family → channels → counts) from the
        # same payloads — computed, never hand-copied (HANDOFF §3 rule 4).
        fam = identity["family"]
        families.setdefault(fam, {"family": fam, "channels": []})
        families[fam]["channels"].append(
            {
                "slug": slug,
                "gene_symbol": gene,
                # Rows carrying at least one normalized parameter value —
                # NOT the raw table-row census: 12 rows repo-wide are
                # qualitative as-reported values (LINEAR / OUTWARD_
                # RECTIFYING / ranges) with every parameter column NULL
                # and therefore no parameter block (spec §4 census note).
                "n_parameterized_rows": sum(
                    b["n_rows"] for b in card["parameters"].values()
                ),
                "n_bioactivity_rows": bioactivity["n_rows"],
                "n_qualitative_rows": qualitative_by_gene.get(gene, 0),
                "n_parameters_covered": sum(
                    1 for b in card["parameters"].values() if b["n_rows"] > 0
                ),
                "parameters": {
                    name: block["n_rows"]
                    for name, block in card["parameters"].items()
                },
            }
        )

        # Search entries (spec Q9): the JSON column arrives already
        # deserialized (SQLAlchemy sa.JSON); UniProt is a slash-separated
        # set (NULL → empty list).
        uniprots = (identity["uniprot_accession"] or "").split("/")
        search_entries.append(
            {
                "type": "channel",
                "slug": slug,
                "label": gene,
                "family": fam,
                "aliases": identity["gene_aliases"] or [],
                "uniprots": [u for u in uniprots if u],
                "url": f"/channels/{slug}/",
            }
        )

    for fam in sorted(families):
        search_entries.append(
            {"type": "family", "label": fam, "url": f"/channels/#{fam}"}
        )
    for name, spec in PARAMETERS.items():
        search_entries.append(
            {
                "type": "parameter",
                "name": name,
                "label": spec.label,
                "url": f"/parameters/{name}/",
            }
        )

    # Parameter comparisons (M3-T5): the library's ``export`` JSON output
    # written VERBATIM, one file per registered parameter — the page and
    # the CLI export cannot drift (the same bytes feed both). The index
    # entry's ``n_rows`` sums the comparison's per-bucket counts,
    # computed — never transcribed (HANDOFF §3 rule 4).
    params_dir = data_dir / "parameters"
    params_dir.mkdir(parents=True, exist_ok=True)
    parameter_index = []
    for name, spec in PARAMETERS.items():
        doc = export(engine, name, format="json")
        path = params_dir / f"{name}.json"
        path.write_text(doc, encoding="utf-8")
        written.append(path)
        parameter_index.append(
            {
                "name": name,
                "label": spec.label,
                "n_rows": sum(r["count"] for r in json.loads(doc)["rows"]),
            }
        )

    # Analysis payloads (P7, spec §8): the four track modules' outputs
    # serialized verbatim — pages read these JSON files, never the DB.
    payloads = analysis_payloads(engine)
    analysis_dir = data_dir / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in payloads.items():
        path = analysis_dir / f"{name}.json"
        _dump(path, payload)
        written.append(path)

    index = {
        "families": [families[fam] for fam in sorted(families)],
        "parameters": parameter_index,
        "totals": totals,
    }
    index_path = data_dir / "index.json"
    _dump(index_path, index)
    written.append(index_path)

    search_path = data_dir / "search-index.json"
    _dump(search_path, {"entries": search_entries})
    written.append(search_path)
    print(f"site data layer: {len(genes)} channel cards -> {channels_dir}")

    return written
