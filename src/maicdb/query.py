"""Read-only query layer for MAIC-DB (M1).

Pure functions over the published SQLite artifact — the CLI in this module
is the library's *first consumer*, not its implementation; later interfaces
(website, API, MCP server) wrap the same functions (vault ``handoff.md`` §4).

Binding rules (``HANDOFF.md`` §3):

* **Read-only** — the engine is always opened with the SQLite ``mode=ro``
  URI; the shipped artifact is never mutated.
* **Evidence chain everywhere** — every number this module returns is
  traceable to its measurement row and verbatim quote.
* **Frozen-layer wording** — PIEZO1/PIEZO2 evidence quotes are
  frozen-layer *unverified*; outputs touching those channels carry the
  §6.7 boilerplate and never render an affirmative verification status.
  The *status* is what this layer computes and renders — verbatim curation
  prose (extractor notes saying "verified this batch", quotes containing
  the word) is source data carried unaltered, with the boilerplate as its
  standing qualifier; this repo never rewrites vault text.
* **No hardcoded data** — gene lists, counts and gap disclosures are
  computed from SQL, never transcribed.
* **Caliber discipline** — one row = one curated measurement; aggregates
  are count/min/median/max with n printed, never inferential.
* **Determinism** — same input, byte-identical output; no timestamps.
* **Modality separation** — P50 (pressure) / T50 (tension) / X50
  (indentation) are distinct physical quantities and are never pooled or
  inter-converted; aggregates additionally group **per stored unit**
  (mmHg/psi, dyn/cm·mN/m, nm/um coexist by design — the loader's
  pre-authorized conversions are cross-magnitude only, so within-modality
  unit splits in the artifact are intentional).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast
from urllib.parse import quote

from sqlalchemy import create_engine, select
from sqlalchemy.engine import Connection, Engine
from sqlalchemy import inspect

from maicdb.models import (
    BiophysicsExperiment,
    Bioactivity,
    Channel,
    Compound,
    Construct,
    EvidenceItem,
    EvidenceSubject,
    ExperimentConstruct,
    Publication,
    Structure,
    UnmappedMeasurement,
    Variant,
)
from maicdb.enums import EvidenceSubjectType
from maicdb.evidence import (
    UNRESOLVED_EVIDENCE_DISCLOSURE,
)
from maicdb.constructs import (
    construct_page,
    construct_payloads_for_experiments,
    construct_traversals_for_experiments,
    variant_construct_page,
)
from maicdb.data_layers import in_scope_entry
from maicdb.parameter_provenance import relationships_for_bioactivity
from maicdb.structure_function import (
    structure_function_page,
    variant_structure_locations,
)
from maicdb.external_references import (
    all_external_references,
    external_references_for_experiments,
    external_references_for_subject,
)

__all__ = [
    "semantic_references",
    "open_readonly",
    "DEFAULT_DB_PATH",
    "PARAMETERS",
    "FROZEN_GENE_SYMBOLS",
    "FROZEN_LAYER_DISCLOSURE",
    "SIGN_CONVENTION_NOTE",
    "THRESHOLD_PARAMETERS",
    "RATIO_MEDIAN_NOTE",
    "UnknownGeneError",
    "AmbiguousGeneError",
    "UnknownParameterError",
    "channel_card",
    "construct_page",
    "bioactivity_card",
    "subject_pages",
    "parameter_comparison",
    "provenance",
    "biophysics_evidence",
    "export",
    "variant_construct_page",
    "structure_function_page",
    "variant_structure_locations",
    "main",
]


def semantic_references(engine: Engine) -> list[dict]:
    """Return the semantic matrix across every supported subject type."""
    return all_external_references(engine)


def subject_pages(engine: Engine) -> list[dict]:
    """Return the five external-reference pages together.

    Every row pairs one supported subject with one supporting semantic
    reference. Subject labels come from the subject rows themselves; the
    convenience accession columns are not used as the reference authority.
    """
    references = semantic_references(engine)
    if not references:
        return []

    with engine.connect() as connection:
        channel_rows = connection.execute(
            select(Channel.id, Channel.maicdb_id, Channel.gene_symbol, Channel.organism)
            .order_by(Channel.gene_symbol, Channel.organism)
        ).all()
        compound_rows = connection.execute(
            select(Compound.id, Compound.maicdb_id, Compound.name)
            .order_by(Compound.name, Compound.maicdb_id)
        ).all()
        variant_rows = connection.execute(
            select(
                Variant.id,
                Variant.maicdb_id,
                Variant.mutation_short,
                Variant.phenotype,
            ).order_by(Variant.mutation_short, Variant.maicdb_id)
        ).all()
        structure_rows = connection.execute(
            select(
                Structure.id,
                Structure.maicdb_id,
                Structure.title,
                Channel.gene_symbol,
            )
            .join(Channel, Structure.channel_id == Channel.id)
            .order_by(Channel.gene_symbol, Structure.maicdb_id)
        ).all()
        experiment_rows = connection.execute(
            select(
                BiophysicsExperiment.id,
                BiophysicsExperiment.maicdb_id,
                BiophysicsExperiment.measurement_id,
                Channel.gene_symbol,
            )
            .join(Channel, BiophysicsExperiment.channel_id == Channel.id)
            .order_by(BiophysicsExperiment.maicdb_id)
        ).all()

    rows_by_subject: dict[str, dict[int, dict]] = {
        "channel": {
            row.id: {
                "maicdb_id": row.maicdb_id,
                "label": f"{row.gene_symbol} ({row.organism})",
                "target": f"/channels/{row.gene_symbol.lower()}/",
                "external_references": [],
            }
            for row in channel_rows
        },
        "compound": {
            row.id: {
                "maicdb_id": row.maicdb_id,
                "label": row.name,
                "target": None,
                "external_references": [],
            }
            for row in compound_rows
        },
        "variant": {
            row.id: {
                "maicdb_id": row.maicdb_id,
                "label": row.mutation_short or row.maicdb_id,
                "detail": row.phenotype,
                "target": None,
                "external_references": [],
            }
            for row in variant_rows
        },
        "structure": {
            row.id: {
                "maicdb_id": row.maicdb_id,
                "label": row.title or row.maicdb_id,
                "detail": row.gene_symbol,
                "target": None,
                "external_references": [],
            }
            for row in structure_rows
        },
        "experiment": {
            row.id: {
                "maicdb_id": row.maicdb_id,
                "label": row.measurement_id or row.maicdb_id,
                "detail": row.gene_symbol,
                "target": (
                    f"/channels/{row.gene_symbol.lower()}/#{row.measurement_id}"
                    if row.measurement_id
                    else None
                ),
                "external_references": [],
            }
            for row in experiment_rows
        },
    }

    page_order = ("channel", "compound", "variant", "structure", "experiment")
    page_rows: dict[str, list[dict]] = {subject_type: [] for subject_type in page_order}
    for reference in references:
        subject = rows_by_subject.get(reference["subject_type"], {}).get(
            reference["subject_id"]
        )
        if subject is None:
            continue
        subject["external_references"].append(
            {key: value for key, value in reference.items() if key not in {
                "subject_type", "subject_id"
            }}
        )
    for subject_type in page_order:
        page_rows[subject_type] = [
            subject
            for subject in rows_by_subject[subject_type].values()
            if subject["external_references"]
        ]
    return [
        {"type": subject_type, "rows": page_rows[subject_type]}
        for subject_type in page_order
    ]

#: Default artifact location (repository layout; override with ``--db``).
DEFAULT_DB_PATH = Path("db") / "maicdb.sqlite"

#: Channels whose evidence quotes are frozen-layer **unverified** (vault
#: data notes §6.7 — an auto-fail wording rule everywhere in this project).
FROZEN_GENE_SYMBOLS = frozenset({"PIEZO1", "PIEZO2"})

#: The §6.7 required boilerplate, verbatim. Outputs touching a frozen
#: channel carry this and never render an affirmative verification status.
FROZEN_LAYER_DISCLOSURE = (
    "PIEZO1/PIEZO2 rows are frozen-layer data whose evidence quotes "
    "have not been re-verified; verification percentages cover the "
    "10 non-frozen layers only."
)

#: Threshold sign-convention wording (vault data notes §6.1 — a caption
#: rule, not data): values keep their as-recorded sign; we never pool or
#: take |value|, so no per-display annotation is owed beyond this note.
SIGN_CONVENTION_NOTE = (
    "values are as recorded (negative P50 = suction; K2P layers all-negative); "
    "no |value| pooling is performed (data notes §6.1)"
)

#: Why direction-blind ratio parameters carry no median: ``ratio_direction``
#: is NULL on every row this load, and cross-direction medians are
#: meaningless. A1 panel p4 semantics: direction-unstated groups report
#: count/min/max only, median left empty.
RATIO_MEDIAN_NOTE = (
    "median omitted: ratio_direction is NULL on every row this load, and "
    "cross-direction medians are meaningless (A1 panel p4 semantics — "
    "direction-unstated groups report count/min/max only)"
)

UNMIGRATED_FACT_FAMILY_DISCLOSURE = UNRESOLVED_EVIDENCE_DISCLOSURE


class UnknownGeneError(ValueError):
    """Raised when a gene symbol matches no channel row."""


class AmbiguousGeneError(ValueError):
    """Raised when a gene symbol matches multiple channel rows — the schema
    splits one gene across organisms (``UNIQUE(gene_symbol, organism_taxid)``;
    e.g. human + mouse PIEZO1). M1 refuses to pick one organism or pool
    across them silently; organism-disambiguated queries are future work."""


class UnknownParameterError(ValueError):
    """Raised when a parameter name is not in the registry."""


@dataclass(frozen=True)
class ParameterSpec:
    """Schema mapping for one Mechano-Gating Card parameter (M1 registry).

    ``column``/``unit_column`` are :class:`BiophysicsExperiment` attribute
    names. Fixed-unit parameters (τ in ms, conductance in pS, …) have the
    unit baked into the column name; threshold value+unit pairs keep both.
    This is *schema* mapping, not data — no measurement values live here.
    """

    column: str
    label: str
    unit_column: str | None = None
    fixed_unit: str | None = None
    #: Ratio parameters whose numerator/denominator direction is unrecorded
    #: (``ratio_direction`` NULL this load) — medians are omitted (see
    #: :data:`RATIO_MEDIAN_NOTE`); count/min/max still reported.
    direction_blind_ratio: bool = False


#: The M1 parameter registry (name → schema mapping). Names follow the
#: HANDOFF §2 examples (``p50``, ``tau_inact``).
PARAMETERS: dict[str, ParameterSpec] = {
    "p50": ParameterSpec("p50_value", "P50 pressure threshold", "p50_unit"),
    "t50": ParameterSpec("t50_value", "T50 tension threshold", "t50_unit"),
    "x50": ParameterSpec("x50_value", "X50 indentation threshold", "x50_unit"),
    "slope": ParameterSpec("slope", "Boltzmann/Hill slope", "slope_unit"),
    "tau_act": ParameterSpec("tau_act_ms", "activation time constant", fixed_unit="ms"),
    "tau_inact": ParameterSpec(
        "tau_inact_ms", "inactivation time constant", fixed_unit="ms"
    ),
    "tau_deact": ParameterSpec(
        "tau_deact_ms", "deactivation time constant", fixed_unit="ms"
    ),
    "conductance": ParameterSpec(
        "conductance_ps", "single-channel conductance", fixed_unit="pS"
    ),
    "reversal_potential": ParameterSpec(
        "reversal_potential_mv", "reversal potential", fixed_unit="mV"
    ),
    "delta_p50": ParameterSpec(
        "delta_p50_value", "ligand/variant-induced P50 shift", "delta_p50_unit"
    ),
    "ion_selectivity_ratio": ParameterSpec(
        "ion_selectivity_ratio", "ion selectivity ratio", direction_blind_ratio=True
    ),
    "ca_permeability": ParameterSpec(
        "ca_permeability", "Ca²⁺ permeability ratio", direction_blind_ratio=True
    ),
    "threshold_fold_shift": ParameterSpec(
        "threshold_fold_shift_value", "threshold fold shift", "threshold_fold_shift_unit"
    ),
    "macroscopic_rise_time": ParameterSpec(
        "macroscopic_rise_time_ms", "macroscopic rise time", fixed_unit="ms"
    ),
    "thermal_threshold": ParameterSpec(
        "thermal_threshold_c", "thermal threshold", fixed_unit="°C"
    ),
    "osmotic_threshold": ParameterSpec(
        "osmotic_threshold_value", "osmotic threshold", "osmotic_threshold_unit"
    ),
}

#: Evidence-chain columns rendered with every number (HANDOFF §3 rule 2).
_EVIDENCE_COLUMNS = (
    "measurement_id",
    "evidence_quote",
    "evidence_location",
    "confidence",
    "extractor_note",
    "condition_key",
    "n",
)


def _enum_name(value: object) -> str:
    """Render a possibly-enum column value from a *name-stored* enum
    column as the plain string stored in the DB."""
    return cast(str, getattr(value, "name", value))


def _enum_value(value: object) -> str:
    """Render a possibly-enum column value from a *value-stored* enum
    column as the plain string stored in the DB."""
    return cast(str, getattr(value, "value", value))


def _require_parameters(names: list[str]) -> None:
    """Raise :class:`UnknownParameterError` listing any unregistered names."""
    unknown = [n for n in names if n not in PARAMETERS]
    if unknown:
        raise UnknownParameterError(
            f"unknown parameter(s) {', '.join(map(repr, unknown))}; "
            f"known: {', '.join(PARAMETERS)}"
        )


def _gene_identity(conn: Connection, gene: str) -> dict:
    """Fetch the identity block for *gene*; raise if unknown.

    The known-gene list in the error is computed from SQL (no hardcoded
    data — HANDOFF §3 rule 4).
    """
    rows = conn.execute(
        select(
            Channel.maicdb_id,
            Channel.gene_symbol,
            Channel.gene_aliases,
            Channel.organism,
            Channel.organism_taxid,
            Channel.uniprot_accession,
            Channel.protein_name,
            Channel.family,
            Channel.activation_mechanism,
            Channel.ortholog_group,
            Channel.summary,
            Channel.id,
        ).where(Channel.gene_symbol == gene)
    ).mappings().all()
    if not rows:
        known = [r[0] for r in conn.execute(select(Channel.gene_symbol).order_by(Channel.gene_symbol))]
        raise UnknownGeneError(
            f"unknown gene {gene!r}; known genes: {', '.join(known)}"
        )
    if len(rows) > 1:
        # One gene, several organisms (schema: UNIQUE(gene_symbol,
        # organism_taxid)) — refuse to pick one silently.
        variants = ", ".join(
            f"{r['organism']} (taxid {r['organism_taxid']})" for r in rows
        )
        raise AmbiguousGeneError(
            f"gene {gene!r} spans {len(rows)} organisms: {variants}; "
            "organism-disambiguated queries are not yet supported"
        )
    identity = dict(rows[0])
    # Render name-stored enum members as their stored names.
    for key in ("family", "activation_mechanism"):
        identity[key] = _enum_name(identity.get(key))
    identity["external_references"] = external_references_for_subject(
        conn, "channel", identity.pop("id")
    )
    return identity


def biophysics_evidence(
    engine: Engine, experiment_ids: list[int]
) -> dict[int, list[dict]]:
    """Resolve normalized Evidence items for biophysics experiments.

    The mapping is keyed by experiment id and preserves all Evidence items,
    supporting the many-to-many shape required by ticket #97.
    """
    resolved: dict[int, list[dict]] = {
        experiment_id: [] for experiment_id in experiment_ids
    }
    if not experiment_ids:
        return resolved
    with engine.connect() as conn:
        table_names = set(inspect(conn).get_table_names())
        if not {"evidence_item", "evidence_subject"}.issubset(table_names):
            return resolved
        rows = conn.execute(
            select(
                EvidenceSubject.subject_id,
                EvidenceItem.maicdb_id,
                EvidenceItem.claim,
                EvidenceItem.source,
                Publication.id.label("publication_id"),
                Publication.doi,
                Publication.title,
                Publication.journal,
                Publication.year,
                Publication.authors,
                Publication.pmid,
                Publication.citation_text,
                EvidenceItem.quote,
                EvidenceItem.location,
                EvidenceItem.evidence_type,
                EvidenceItem.confidence,
                EvidenceItem.curator_note,
                EvidenceItem.review_state,
                EvidenceItem.review_timestamp,
            )
            .join(EvidenceItem, EvidenceSubject.evidence_item_id == EvidenceItem.id)
            .join(
                Publication,
                EvidenceItem.publication_id == Publication.id,
                isouter=True,
            )
            .where(
                EvidenceSubject.subject_type
                == EvidenceSubjectType.BIOPHYSICS_EXPERIMENT,
                EvidenceSubject.subject_id.in_(experiment_ids),
            )
            .order_by(EvidenceSubject.subject_id, EvidenceItem.maicdb_id)
        ).mappings()
        for row in rows:
            item = dict(row)
            publication = {
                "id": item.pop("publication_id"),
                "doi": item.pop("doi"),
                "title": item.pop("title"),
                "journal": item.pop("journal"),
                "year": item.pop("year"),
                "authors": item.pop("authors"),
                "pmid": item.pop("pmid"),
                "citation_text": item.pop("citation_text"),
            }
            item["publication"] = publication if publication["id"] is not None else None
            item["evidence_type"] = _enum_value(item["evidence_type"])
            item["confidence"] = _enum_value(item["confidence"])
            item["review_state"] = _enum_value(item["review_state"])
            resolved[item.pop("subject_id")].append(item)
    return resolved


def normalized_evidence(
    engine: Engine, subject_type: EvidenceSubjectType, subject_ids: list[int]
) -> dict[int, list[dict]]:
    """Resolve normalized Evidence items for any supported fact family."""
    resolved: dict[int, list[dict]] = {subject_id: [] for subject_id in subject_ids}
    if not subject_ids:
        return resolved
    with engine.connect() as conn:
        table_names = set(inspect(conn).get_table_names())
        if not {"evidence_item", "evidence_subject"}.issubset(table_names):
            return resolved
        rows = conn.execute(
            select(
                EvidenceSubject.subject_id,
                EvidenceItem.maicdb_id,
                EvidenceItem.claim,
                EvidenceItem.source,
                Publication.id.label("publication_id"),
                Publication.doi,
                Publication.title,
                Publication.journal,
                Publication.year,
                Publication.authors,
                Publication.pmid,
                Publication.citation_text,
                EvidenceItem.quote,
                EvidenceItem.location,
                EvidenceItem.evidence_type,
                EvidenceItem.confidence,
                EvidenceItem.curator_note,
                EvidenceItem.review_state,
                EvidenceItem.review_timestamp,
            )
            .join(EvidenceItem, EvidenceSubject.evidence_item_id == EvidenceItem.id)
            .join(Publication, EvidenceItem.publication_id == Publication.id, isouter=True)
            .where(
                EvidenceSubject.subject_type == subject_type,
                EvidenceSubject.subject_id.in_(subject_ids),
            )
            .order_by(EvidenceSubject.subject_id, EvidenceItem.maicdb_id)
        ).mappings()
        for row in rows:
            item = dict(row)
            publication = {
                "id": item.pop("publication_id"),
                "doi": item.pop("doi"),
                "title": item.pop("title"),
                "journal": item.pop("journal"),
                "year": item.pop("year"),
                "authors": item.pop("authors"),
                "pmid": item.pop("pmid"),
                "citation_text": item.pop("citation_text"),
            }
            item["publication"] = publication if publication["id"] is not None else None
            item["evidence_type"] = _enum_value(item["evidence_type"])
            item["confidence"] = _enum_value(item["confidence"])
            item["review_state"] = _enum_value(item["review_state"])
            resolved[item.pop("subject_id")].append(item)
    return resolved


def _data_layers(*keys: str) -> dict[str, str]:
    return {key.split(".")[-1]: in_scope_entry(key).layer.value for key in keys}


def _conversion_provenance(
    value, unit, value_as_reported, unit_as_reported
) -> str:
    if value_as_reported is None and unit_as_reported is None:
        return "source-reported pair not recorded for this parameter"
    source = f"{value_as_reported} {unit_as_reported or ''}".strip()
    normalized = f"{value} {unit or ''}".strip()
    try:
        same_value = value is not None and float(value_as_reported) == float(
            value
        )
    except (TypeError, ValueError):
        same_value = False
    source_unit = (unit_as_reported or "").replace(" ", "").casefold()
    normalized_unit = (unit or "").replace(" ", "").casefold()
    if same_value and source_unit == normalized_unit:
        return "none; source value and unit retained"
    return f"converted {source} to {normalized}; sources and normalized values are retained"


def channel_card(
    engine: Engine, gene: str, parameters: list[str] | None = None
) -> dict:
    """Identity block + parameter blocks with per-row evidence for *gene*.

    ``parameters=None`` renders **every** registry parameter — blocks with
    zero rows are reported (``n_rows: 0``), never hidden (HANDOFF §5).
    Rows are ordered by ``(measurement_id, maicdb_id)`` — the second key
    is NOT NULL and unique, so tied/NULL ids stay byte-stable.
    """
    names = list(PARAMETERS) if parameters is None else list(parameters)
    _require_parameters(names)

    with engine.connect() as conn:
        card: dict = {"gene": _gene_identity(conn, gene), "parameters": {}}
        if gene in FROZEN_GENE_SYMBOLS:
            card["frozen_layer_disclosure"] = FROZEN_LAYER_DISCLOSURE
        for name in names:
            spec = PARAMETERS[name]
            value_col = getattr(BiophysicsExperiment, spec.column)
            # maicdb_id leads every row: the stable per-row reference key
            # (issue #12, additive slice) — attribution via measurement_id
            # can stay NULL at the schema level without losing the key.
            cols = [BiophysicsExperiment.id, BiophysicsExperiment.maicdb_id, value_col]
            if spec.unit_column is not None:
                cols.append(getattr(BiophysicsExperiment, spec.unit_column))
            # value/unit_as_reported ride along for every parameter — the
            # loader stores the pre-conversion original whenever it converted
            cols.append(BiophysicsExperiment.value_as_reported)
            cols.append(BiophysicsExperiment.unit_as_reported)
            cols.extend(getattr(BiophysicsExperiment, c) for c in _EVIDENCE_COLUMNS)
            rows = [
                dict(r)
                for r in conn.execute(
                    select(*cols)
                    .join(Channel, BiophysicsExperiment.channel_id == Channel.id)
                    .where(Channel.gene_symbol == gene, value_col.is_not(None))
                    .order_by(
                        BiophysicsExperiment.measurement_id,
                        BiophysicsExperiment.maicdb_id,
                    )
                ).mappings()
            ]
            experiment_ids = [row["id"] for row in rows]
            evidence = normalized_evidence(
                engine,
                EvidenceSubjectType.BIOPHYSICS_EXPERIMENT,
                experiment_ids,
            )
            constructs = construct_traversals_for_experiments(
                engine,
                experiment_ids,
            )
            for index, r in enumerate(rows):
                experiment_id = r.pop("id")
                # Normalize column names to the card vocabulary: the value
                # column is always "value", the unit column always "unit"
                # (plain str — value-stored enum members render as "mmHg").
                r["value"] = r.pop(spec.column)
                if spec.unit_column is not None:
                    r["unit"] = _enum_value(r.pop(spec.unit_column))
                else:
                    r["unit"] = spec.fixed_unit
                r["data_layers"] = _data_layers(
                    "channel_card.value_as_reported",
                    "channel_card.unit_as_reported",
                    "channel_card.value",
                )
                r["parameter_provenance"] = {
                    "value_as_reported": r["value_as_reported"],
                    "unit_as_reported": r["unit_as_reported"],
                    "conversion": _conversion_provenance(
                        r["value"],
                        r["unit"],
                        r["value_as_reported"],
                        r["unit_as_reported"],
                    ),
                    "evidence_ids": [
                        item["maicdb_id"] for item in evidence[experiment_id]
                    ],
                }
                r["evidence"] = evidence[experiment_id]
                r["constructs"] = constructs[experiment_id]
                if not r["evidence"]:
                    r["unresolved_evidence_disclosure"] = UNRESOLVED_EVIDENCE_DISCLOSURE
                r["external_references"] = external_references_for_subject(
                    conn, "experiment", experiment_id
                )
            card["parameters"][name] = {
                "label": spec.label,
                "n_rows": len(rows),
                "rows": rows,
            }
    return card


def bioactivity_card(engine: Engine, gene: str) -> dict:
    """Compound↔channel measurement rows for *gene* — the card page's
    bioactivity block (spec §3 Q11).

    Rows carry the compound name, the measured activity
    (``activity_type``/``activity_value``/``activity_units``/``relation``),
    the verbatim ``assay_description``, and the full evidence chain
    (:data:`_EVIDENCE_COLUMNS`) — the same per-row contract as
    :func:`channel_card`, so a page renders both block kinds with one
    expansion pattern. Ordering matches it too: ``(measurement_id,
    maicdb_id)`` with the NOT NULL unique ``maicdb_id`` as tie-break.

    A zero-row gene reports ``{"gene": gene, "n_rows": 0, "rows": []}``
    — the CALLER
    decides visibility (spec Q11 shows the bioactivity block only where
    data exists; the 16 parameter blocks, by contrast, are never hidden).
    A frozen-layer gene's bioactivity rows are PIEZO rows: the §6.7
    boilerplate rides the payload (rule 3 — the wording follows the
    evidence itself, the same policy as :func:`provenance`).

    Name-stored vocabularies render by their stored member NAME
    (``activity_type`` ``"KD"``, ``source_db`` ``"LITERATURE"``) — the
    DB-stored form, the rule :func:`_gene_identity` applies to ``family``.
    Columns all-NULL in data-v1.0 (``pchembl``, ``assay_format``,
    ``cell_line``, ``target_species``, ``target_chembl_id`` — census
    136/136) stay out of the payload: they owe the page nothing until
    data exists.
    """
    with engine.connect() as conn:
        # Unknown/ambiguous gene → the same clean errors as channel_card
        # (an empty bioactivity card must not mask a typo'd gene symbol).
        _gene_identity(conn, gene)
        rows = [
            dict(r)
            for r in conn.execute(
                select(
                    Bioactivity.id,
                    Bioactivity.maicdb_id,
                    Bioactivity.measurement_id,
                    Compound.name.label("compound_name"),
                    Bioactivity.activity_type,
                    Bioactivity.activity_value,
                    Bioactivity.activity_units,
                    Bioactivity.relation,
                    Bioactivity.source_db,
                    Bioactivity.assay_description,
                    *(getattr(Bioactivity, c) for c in _EVIDENCE_COLUMNS),
                    Compound.id.label("compound_id"),
                    Bioactivity.channel_id,
                )
                .join(Channel, Bioactivity.channel_id == Channel.id)
                .join(Compound, Bioactivity.compound_id == Compound.id)
                .where(Channel.gene_symbol == gene)
                .order_by(Bioactivity.measurement_id, Bioactivity.maicdb_id)
            ).mappings()
        ]
        evidence = normalized_evidence(
            engine, EvidenceSubjectType.BIOACTIVITY, [row["id"] for row in rows]
        )
        fact_pairs = [(row["compound_id"], row["channel_id"]) for row in rows]
        relationships = relationships_for_bioactivity(engine, fact_pairs)
        for row in rows:
            row["evidence"] = evidence[row["id"]]
            row["data_layers"] = _data_layers("bioactivity_card.activity_value")
            row["parameter_provenance"] = {
                "activity_value_as_reported": None,
                "activity_units_as_reported": None,
                "conversion": (
                    "source-reported activity pair unavailable; curated value "
                    "retained"
                ),
                "evidence_ids": [
                    item["maicdb_id"] for item in row["evidence"]
                ],
            }
            row.pop("id")
            if not row["evidence"]:
                row["unresolved_evidence_disclosure"] = UNRESOLVED_EVIDENCE_DISCLOSURE
        for r in rows:
            r["activity_type"] = _enum_name(r["activity_type"])
            r["source_db"] = _enum_name(r["source_db"])
            compound_id = r.pop("compound_id")
            channel_id = r.pop("channel_id")
            r["relationship"] = relationships[(compound_id, channel_id)]
            r["external_references"] = external_references_for_subject(
                conn, "compound", compound_id
            )
    card: dict = {"gene": gene, "n_rows": len(rows), "rows": rows}
    if gene in FROZEN_GENE_SYMBOLS:
        card["frozen_layer_disclosure"] = FROZEN_LAYER_DISCLOSURE
    return card


def parameter_comparison(engine: Engine, parameter: str) -> list[dict]:
    """Gene × parameter aggregate table: count/min/median/max **per stored
    unit**, every channel row included (zero-count genes reported, not
    hidden — HANDOFF §3 rules 4–5).

    Caliber discipline: one row = one curated measurement; ``count`` is the
    aggregate n. The per-row replicate counts (TEXT, often ranges) are *not*
    parsed into aggregates — they surface per-row in :func:`channel_card`.
    Each aggregate row carries its ``measurement_ids`` (rule 2: every
    printed number stays one step from its verbatim quote via
    :func:`provenance`). As-recorded value/unit strings are not aggregable
    across a unit group and are preserved per-row in :func:`channel_card`
    and :func:`provenance` — this table aggregates the normalized columns.

    Units are never pooled or inter-converted (rule 7): a gene measuring in
    both mmHg and psi gets two rows. A NULL stored unit (``slope`` in
    data-v1.0; unit-less parameters such as ``ion_selectivity_ratio``) is
    likewise its own bucket — those rows aggregate under ``unit=None`` and
    are reported, never erased (rule 5; rendered as an empty CSV cell /
    JSON ``null``). Fixed-unit parameters (τ ms, pS, …) aggregate under
    their baked-in unit. Output ordering is deterministic: gene asc, then
    unit under a total order — ``None`` first, then the empty string, then
    named units.
    """
    _require_parameters([parameter])
    spec = PARAMETERS[parameter]
    value_col = getattr(BiophysicsExperiment, spec.column)

    with engine.connect() as conn:
        # Gene list computed from SQL (rule 4) — family rides along so
        # consumers can group without a second query. A gene spanning
        # organisms (schema-supported) would pool or duplicate rows
        # silently, so it fails loudly instead.
        gene_rows = conn.execute(
            select(
                Channel.gene_symbol,
                Channel.family,
                Channel.organism,
                Channel.organism_taxid,
                Channel.id,
            ).order_by(Channel.gene_symbol, Channel.organism)
        ).all()
        by_gene: dict[str, list] = {}
        for g in gene_rows:
            by_gene.setdefault(g[0], []).append(g)
        for gene_symbol, entries in by_gene.items():
            if len(entries) > 1:
                variants = ", ".join(
                    f"{e[2]} (taxid {e[3]})" for e in entries
                )
                raise AmbiguousGeneError(
                    f"gene {gene_symbol!r} spans {len(entries)} organisms: "
                    f"{variants}; organism-disambiguated comparisons are "
                    "not yet supported"
                )
        genes = [
            (g, entries[0][1], entries[0][4]) for g, entries in by_gene.items()
        ]
        unit_col = (
            getattr(BiophysicsExperiment, spec.unit_column)
            if spec.unit_column is not None
            else None
        )
        rows_query = (
            select(
                Channel.gene_symbol,
                value_col,
                BiophysicsExperiment.measurement_id,
                # NOT NULL + unique: the total-order tie-break for rows
                # whose measurement_id ties or is NULL.
                BiophysicsExperiment.maicdb_id,
                BiophysicsExperiment.id,
                *([unit_col] if unit_col is not None else []),
            )
            .join(Channel, BiophysicsExperiment.channel_id == Channel.id)
            .where(value_col.is_not(None))
        )
        rows = conn.execute(rows_query).all()
        experiment_ids = [
            int(row[4])
            for row in rows
        ]
        parameter_references = external_references_for_experiments(
            engine, experiment_ids
        )

    construct_ids_by_experiment = {
        experiment_id: [
            construct["construct"]["maicdb_id"]
            for construct in construct_traversals_for_experiments(
                engine, [experiment_id]
            )[experiment_id]
        ]
        for experiment_id in (row[4] for row in rows)
    }
    structure_ids_by_experiment = {
        experiment_id: []
        for experiment_id in (row[4] for row in rows)
    }
    with engine.connect() as conn:
        structure_links = conn.execute(
            select(
                ExperimentConstruct.experiment_id,
                Structure.id,
            )
            .join(Construct, ExperimentConstruct.construct_id == Construct.id)
            .join(Structure, Construct.structure_id == Structure.id)
            .where(
                ExperimentConstruct.experiment_id.in_(
                    structure_ids_by_experiment
                ),
                Structure.id.is_not(None),
            )
        ).all()
    for experiment_id, structure_id in structure_links:
        structure_ids_by_experiment[experiment_id].append(structure_id)
    construct_ids_by_experiment = {
        experiment_id: [
            construct["maicdb_id"]
            for construct in construct_payloads_for_experiments(
                engine, [experiment_id]
            )[experiment_id]
        ]
        for experiment_id in (row[4] for row in rows)
    }

    evidence_ids_by_experiment = {
        experiment_id: [item["maicdb_id"] for item in items]
        for experiment_id, items in biophysics_evidence(
            engine, [row[4] for row in rows]
        ).items()
    }
    grouped: dict[
        tuple[str, str | None],
        list[tuple[float, str | None, str, list[str], int]],
    ] = {}
    for row in rows:
        gene, value, mid, mdb, experiment_id = row[:5]
        unit = row[-1] if unit_col is not None else spec.fixed_unit
        unit = _enum_value(unit)  # plain str ("mmHg", not member)
        evidence_ids = evidence_ids_by_experiment[experiment_id]
        grouped.setdefault((gene, unit), []).append(
            (value, mid, mdb, evidence_ids, experiment_id)
        )

    out: list[dict] = []
    for gene, family, channel_id in genes:
        family_name = _enum_name(family)
        # NULL units are their own bucket (reported, never erased — rule 5).
        # ``key`` keeps the order TOTAL and documented: None first, then the
        # empty string, then named units (``u or ""`` alone would tie None
        # and "" and fall back to SQL row order).
        gene_units = sorted(
            (u for (g, u) in grouped if g == gene),
            key=lambda u: (u is not None, u or ""),
        )
        if gene_units:
            for unit in gene_units:
                # deterministic total order even when measurement_id is
                # NULL (nullable) or values tie: (value, mid, maicdb_id),
                # with maicdb_id NOT NULL + unique as the final tie-break.
                pairs = sorted(
                    grouped[(gene, unit)],
                    key=lambda p: (p[0], p[1] or "", p[2]),
                )
                values = [v for v, *_ in pairs]
                # round(..., 6) mirrors the loader's converted-value precision
                # and keeps exports byte-stable across float repr changes.
                row = {
                    "gene": gene,
                    "family": family_name,
                    "parameter": parameter,
                    "unit": unit,
                    "count": len(values),
                    "min": round(values[0], 6),
                    "median": round(statistics.median(values), 6),
                    "max": round(values[-1], 6),
                    "measurement_ids": [pair[1] for pair in pairs],
                    "evidence_ids": sum(
                        (pair[3] for pair in pairs), []
                    ),
                    "construct_ids": sum(
                        (
                            construct_ids_by_experiment[experiment_id]
                            for *_, experiment_id in pairs
                        ),
                        [],
                    ),
                    "structure_ids": sum(
                        (
                            structure_ids_by_experiment[experiment_id]
                            for *_, experiment_id in pairs
                        ),
                        [],
                    ),
                    "external_references": parameter_references,
                    "data_layer": in_scope_entry(
                        "parameter_comparison.value_statistics"
                    ).layer.value,
                    "parameter_provenance": {
                        "conversion": (
                            "aggregates combine normalization-stable "
                            "values; per-row conversion provenance is "
                            "exposed by channel_card"
                        ),
                    "evidence_ids": sum((pair[3] for pair in pairs), []),
                    },
                }
                _decorate_aggregate_row(row, gene, spec)
                out.append(row)
        else:
            row = {
                "gene": gene,
                "family": family_name,
                "parameter": parameter,
                "unit": None,
                "count": 0,
                "min": None,
                "median": None,
                "max": None,
                "measurement_ids": [],
                "evidence_ids": [],
                "construct_ids": [],
                "structure_ids": [],
                "external_references": parameter_references,
                "data_layer": in_scope_entry(
                    "parameter_comparison.value_statistics"
                ).layer.value,
                "parameter_provenance": {
                    "conversion": (
                        "no normalized parameter rows underlie this entity "
                        "and parameter"
                    ),
                    "evidence_ids": [],
                },
            }
            _decorate_aggregate_row(row, gene, spec)
            out.append(row)
    return out


def _decorate_aggregate_row(row: dict, gene: str, spec: ParameterSpec) -> None:
    """Attach the wording/caliber riders an aggregate row owes:

    * rule 3 — rows of a frozen-layer channel carry the §6.7 boilerplate on
      the row itself (counted **and** zero rows: library consumers render
      rows standalone, and a zero-count PIEZO row is still a PIEZO row);
    * A1 ratio-direction rule — direction-blind ratio rows omit the median
      (cross-direction medians are meaningless) and say so in ``note``.
    """
    if gene in FROZEN_GENE_SYMBOLS:
        row["frozen_layer_disclosure"] = FROZEN_LAYER_DISCLOSURE
    if spec.direction_blind_ratio and row["count"] > 0:
        row["median"] = None
        row["note"] = RATIO_MEDIAN_NOTE


#: Every table carrying a measurement evidence chain (searched in this
#: order by :func:`provenance`).
_EVIDENCE_TABLES = (BiophysicsExperiment, Bioactivity, UnmappedMeasurement)


def provenance(engine: Engine, measurement_id: str) -> dict | None:
    """The full evidence row for *measurement_id*, or None if unknown.

    Searches every evidence-carrying table (biophysics, bioactivity,
    unmapped gap archive) and returns the row with its ``table`` name and
    gene symbol attached — one-click provenance for any printed number.
    Rows belonging to a frozen-layer channel carry the §6.7 boilerplate
    (rule 3: the wording rule follows the evidence itself, so it holds on
    this path too). ``None`` is a clean miss (a NULL comparison would
    compile to ``IS NULL`` and match an arbitrary unattributed row).
    """
    if measurement_id is None:
        return None
    with engine.connect() as conn:
        for model in _EVIDENCE_TABLES:
            row = conn.execute(
                select(model).where(model.measurement_id == measurement_id)
            ).mappings().first()
            if row is not None:
                out = {k: v for k, v in dict(row).items() if k != "channel_id"}
                out["table"] = model.__tablename__
                out["data_layers"] = _data_layers("provenance.value")
                if model is BiophysicsExperiment:
                    subject_type = EvidenceSubjectType.BIOPHYSICS_EXPERIMENT
                else:
                    subject_type = (
                        EvidenceSubjectType.BIOACTIVITY
                        if model is Bioactivity
                        else EvidenceSubjectType.UNMAPPED_MEASUREMENT
                    )
                out["evidence"] = normalized_evidence(
                    engine, subject_type, [row["id"]]
                )[row["id"]]
                if not out["evidence"]:
                    out["unresolved_evidence_disclosure"] = UNRESOLVED_EVIDENCE_DISCLOSURE
                gene = conn.execute(
                    select(Channel.gene_symbol).where(Channel.id == row["channel_id"])
                ).scalar_one_or_none()
                out["gene"] = gene
                if gene in FROZEN_GENE_SYMBOLS:
                    out["frozen_layer_disclosure"] = FROZEN_LAYER_DISCLOSURE
                return out
    return None


#: Column order of the comparison export (CSV header and JSON row order).
#: ``note`` is empty except on rows carrying a caliber rider (e.g. the
#: ratio-median omission); the frozen-layer disclosure rides CSV exports
#: via stderr, not a column.
_EXPORT_COLUMNS = (
    "gene",
    "family",
    "parameter",
    "unit",
    "count",
    "min",
    "median",
    "max",
    "measurement_ids",
    "evidence_ids",
    "construct_ids",
    "structure_ids",
    "external_references",
    "data_layer",
    "parameter_provenance",
    "note",
)

#: Parameters whose sign convention is disclosed alongside the values
#: (vault data notes §6.1 — thresholds keep as-recorded signs). Public:
#: the site card page (M3-T4) renders the same note on the same set as the
#: CLI, and must not re-derive the membership by hand.
THRESHOLD_PARAMETERS = frozenset({"p50", "t50", "x50", "delta_p50"})


def export(
    engine: Engine,
    parameter: str,
    format: Literal["csv", "json"] = "csv",
    *,
    disclose: bool = True,
) -> str:
    """Deterministic serialization of a parameter comparison (rule 6).

    * ``csv`` — pure data on stdout; when the result touches a frozen
      channel, the §6.7 boilerplate goes to **stderr** so the data stream
      stays clean while the wording rule still holds everywhere.
      ``measurement_ids`` and ``evidence_ids`` cells are ``;``-joined.
    * ``json`` — ``{"parameter": …, "rows": […], "frozen_layer_disclosure": …}``
      (the disclosure field appears whenever a frozen gene is listed, zero-
      count rows included; threshold parameters add a ``sign_convention``
      note; direction-blind ratio rows carry a per-row ``note`` and no
      median).

    ``disclose=False`` is the in-process escape hatch (gate digest NIT-1):
    it silences the CSV stderr companion, so an embedded consumer owns the
    wording rule itself. The CLI keeps the default. JSON is unaffected —
    its disclosures ride as fields either way.

    No timestamps anywhere; identical inputs produce byte-identical output.
    """
    rows = parameter_comparison(engine, parameter)
    reference_keys = set()
    parameter_references = []
    for row in rows:
        for reference in row["external_references"]:
            key = (
                reference["resource"],
                reference["external_id"],
                reference["relationship"],
                reference["url"],
                reference["external_version"],
            )
            if key not in reference_keys:
                reference_keys.add(key)
                parameter_references.append(reference)

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(_EXPORT_COLUMNS)
        for r in rows:
            writer.writerow(
                [
                    # measurement_id is nullable: an unattributed row renders
                    # an explicit marker instead of crashing the join.
                    ";".join(
                        mid if mid is not None else "(unattributed)"
                        for mid in r["measurement_ids"]
                    )
                    if col == "measurement_ids"
                    else json.dumps(
                        r[col], sort_keys=True, ensure_ascii=False, separators=(",", ":")
                    )
                    if col == "external_references"
                    else ";".join(eid for eid in r["evidence_ids"])
                    if col == "evidence_ids"
                    else r.get(col, "")
                    for col in _EXPORT_COLUMNS
                ]
            )
        if disclose:
            _disclose_to_stderr(rows, parameter)
        return buf.getvalue()

    if format == "json":
        doc: dict = {
            "parameter": parameter,
            "external_references": parameter_references,
            "data_layer": in_scope_entry(
                "parameter_comparison.value_statistics"
            ).layer.value,
            "rows": rows,
        }
        if parameter in THRESHOLD_PARAMETERS:
            doc["sign_convention"] = SIGN_CONVENTION_NOTE
        if _touches_frozen(rows):
            doc["frozen_layer_disclosure"] = FROZEN_LAYER_DISCLOSURE
        return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"

    raise ValueError(f"unknown format {format!r}; expected 'csv' or 'json'")


def _touches_frozen(rows: list[dict]) -> bool:
    """True when any row — counted or zero — belongs to a frozen-layer
    channel. Zero-count PIEZO rows are still PIEZO rows: exports listing
    them carry the boilerplate (same policy as a zero-row PIEZO2 card)."""
    return any(r["gene"] in FROZEN_GENE_SYMBOLS for r in rows)


def _disclose_to_stderr(rows: list[dict], parameter: str) -> None:
    """CSV companion for the wording rule: the boilerplate must accompany
    piezo numbers, but stdout must remain pure data (rule 6). Threshold
    parameters also disclose the sign convention (§6.1)."""
    if parameter in THRESHOLD_PARAMETERS:
        print(f"sign convention: {SIGN_CONVENTION_NOTE}", file=sys.stderr)
    if _touches_frozen(rows):
        print(FROZEN_LAYER_DISCLOSURE, file=sys.stderr)


# --------------------------------------------------------------------------- #
# Rendering + CLI (the library's first consumer)
# --------------------------------------------------------------------------- #
def _or_not_recorded(value: object) -> str:
    """Render a nullable evidence-chain field explicitly — an absent quote,
    location, or extractor note must not silently shorten the chain
    (HANDOFF §2 lists all of them on every card row)."""
    return "(not recorded)" if value is None else str(value)


def _unattributed(value: object) -> str:
    """Render a nullable measurement_id explicitly — matches the CSV
    export's ``(unattributed)`` marker (a literal ``None`` would print the
    Python repr)."""
    return "(unattributed)" if value is None else str(value)


def _render_card(card: dict) -> str:
    """Human-readable channel card — deterministic plain text."""
    gene = card["gene"]
    lines = [
        f"{gene['gene_symbol']} — {gene['organism']} (family {gene['family']})"
    ]
    if gene.get("uniprot_accession"):
        lines.append(f"UniProt: {gene['uniprot_accession']}")
    if gene.get("ortholog_group"):
        lines.append(f"ortholog group: {gene['ortholog_group']}")
    if "frozen_layer_disclosure" in card:
        lines.append(f"NOTE: {card['frozen_layer_disclosure']}")

    for name, block in card["parameters"].items():
        suffix = "" if block["n_rows"] else "  [reported, not hidden]"
        lines.append("")
        lines.append(
            f"{name} — {block['label']} ({block['n_rows']} row"
            f"{'s' if block['n_rows'] != 1 else ''}){suffix}"
        )
        if name in THRESHOLD_PARAMETERS:
            lines.append(f"    sign convention: {SIGN_CONVENTION_NOTE}")
        for r in block["rows"]:
            as_reported = ""
            if r.get("value_as_reported") is not None:
                as_reported = (
                    f"  (as reported: {r['value_as_reported']}"
                    f"{' ' + r['unit_as_reported'] if r.get('unit_as_reported') else ''})"
                )
            lines.append(
                f"  {_unattributed(r.get('measurement_id'))}  {r['value']} {r['unit'] or ''}"
                f"{as_reported}  confidence={_or_not_recorded(r.get('confidence'))}"
                f"  n={_or_not_recorded(r.get('n'))}"
            )
            lines.append(f"    quote: {_or_not_recorded(r.get('evidence_quote'))}")
            lines.append(f"    location: {_or_not_recorded(r.get('evidence_location'))}")
            lines.append(
                f"    extractor_note: {_or_not_recorded(r.get('extractor_note'))}"
            )
            lines.append(
                f"    condition_key: {_or_not_recorded(r.get('condition_key'))}"
            )
            if r.get("unmigrated_evidence_disclosure") is not None:
                lines.append(
                    f"    evidence_migration: "
                    f"{r['unmigrated_evidence_disclosure']}"
                )
            for item in r.get("evidence", []):
                evidence_id = item.get("maicdb_id")
                publication = item.get("publication")
                publication_trace = "not recorded"
                if publication is not None:
                    publication_trace = "; ".join(
                        str(value)
                        for value in (
                            publication.get("id"),
                            publication.get("doi"),
                            publication.get("title"),
                        )
                        if value is not None
                    )
                lines.extend(
                    [
                        f"    evidence: {evidence_id}",
                        f"      claim: {_or_not_recorded(item.get('claim'))}",
                        f"      source: {_or_not_recorded(item.get('source'))}",
                        f"      publication: {publication_trace}",
                        f"      quote: {_or_not_recorded(item.get('quote'))}",
                        f"      location: {_or_not_recorded(item.get('location'))}",
                        f"      evidence_type: {_enum_value(item.get('evidence_type'))}",
                        f"      confidence: "
                        f"{_or_not_recorded(_enum_value(item.get('confidence')))}",
                        f"      curator_note: {_or_not_recorded(item.get('curator_note'))}",
                        f"      review_state: {_enum_value(item.get('review_state'))}",
                        f"      review_timestamp: {_or_not_recorded(item.get('review_timestamp'))}",
                    ]
                )
    return "\n".join(lines) + "\n"


def _render_provenance(ev: dict) -> str:
    """Human-readable evidence row — every evidence-chain field renders,
    with absent ones explicit (``(not recorded)``), so the chain's shape is
    constant per row (HANDOFF §2/§3 rule 2)."""
    lines = [f"{ev['measurement_id']} ({ev['table']}, gene {ev['gene']})"]
    if "frozen_layer_disclosure" in ev:
        lines.append(f"NOTE: {ev['frozen_layer_disclosure']}")
    for key in ("maicdb_id", "evidence_quote", "evidence_location",
                "confidence", "extractor_note", "condition_key", "n"):
        lines.append(f"{key}: {_or_not_recorded(ev.get(key))}")
    if ev.get("unmigrated_evidence_disclosure") is not None:
        lines.append(f"evidence_migration: {ev['unmigrated_evidence_disclosure']}")
    for item in ev.get("evidence", []):
        publication = item.get("publication")
        publication_trace = "not recorded"
        if publication is not None:
            publication_trace = "; ".join(
                str(value)
                for value in (
                    publication.get("id"),
                    publication.get("doi"),
                    publication.get("title"),
                )
                if value is not None
            )
        lines.extend(
            [
                f"evidence_item: {item.get('maicdb_id')}",
                f"  claim: {_or_not_recorded(item.get('claim'))}",
                f"  source: {_or_not_recorded(item.get('source'))}",
                f"  publication: {publication_trace}",
                f"  quote: {_or_not_recorded(item.get('quote'))}",
                f"  location: {_or_not_recorded(item.get('location'))}",
                f"  evidence_type: {_enum_value(item.get('evidence_type'))}",
                f"  confidence: "
                f"{_or_not_recorded(_enum_value(item.get('confidence')))}",
                f"  curator_note: {_or_not_recorded(item.get('curator_note'))}",
                f"  review_state: {_enum_value(item.get('review_state'))}",
                f"  review_timestamp: {_or_not_recorded(item.get('review_timestamp'))}",
            ]
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """``maicdb-query`` — the library's first consumer (argparse, mirroring
    the repo's existing console scripts).

    Subcommands:
      channel GENE [--parameter P ...]   channel card with evidence
      export --parameter P [--format F]  comparison table (csv|json)
      provenance MEASUREMENT_ID          full evidence row
    """
    parser = argparse.ArgumentParser(
        prog="maicdb-query",
        description="Query the published MAIC-DB artifact (read-only).",
    )
    parser.add_argument(
        "--db", type=Path, default=DEFAULT_DB_PATH,
        help=f"path to the SQLite artifact (default: {DEFAULT_DB_PATH})",
    )
    # --db is also accepted *after* the subcommand (SUPPRESS keeps the
    # subparser default from clobbering an explicit pre-subcommand value).
    db_parent = argparse.ArgumentParser(add_help=False)
    db_parent.add_argument("--db", type=Path, default=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)

    p_channel = sub.add_parser(
        "channel", parents=[db_parent], help="channel card + evidence"
    )
    p_channel.add_argument("gene", help="gene symbol, e.g. PIEZO1")
    p_channel.add_argument(
        "--parameter", action="append", metavar="P",
        help="restrict the card to parameter P (repeatable); default: all",
    )

    p_export = sub.add_parser(
        "export", parents=[db_parent], help="gene × parameter comparison table"
    )
    p_export.add_argument("--parameter", required=True, help="e.g. p50, tau_inact")
    p_export.add_argument(
        "--format", choices=("csv", "json"), default="csv",
        help="output format (default: csv)",
    )

    p_prov = sub.add_parser(
        "provenance", parents=[db_parent], help="full evidence row"
    )
    p_prov.add_argument("measurement_id", help="e.g. PIEZO1-EX-00005")

    args = parser.parse_args(argv)
    try:
        engine = open_readonly(args.db)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        if args.command == "channel":
            card = channel_card(engine, args.gene, parameters=args.parameter)
            sys.stdout.write(_render_card(card))
        elif args.command == "export":
            sys.stdout.write(export(engine, args.parameter, format=args.format))
        else:
            ev = provenance(engine, args.measurement_id)
            if ev is None:
                print(
                    f"error: unknown measurement_id {args.measurement_id!r}",
                    file=sys.stderr,
                )
                return 1
            sys.stdout.write(_render_provenance(ev))
    except UnknownGeneError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except AmbiguousGeneError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except UnknownParameterError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        engine.dispose()
    return 0


def open_readonly(path: str | Path) -> Engine:
    """Open *path* as a read-only SQLite engine (``mode=ro`` URI).

    Raises ``FileNotFoundError`` for a missing artifact — a query layer
    should never silently create an empty database.
    """
    resolved = Path(path).resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"MAIC-DB artifact not found: {resolved}")
    # Canonical read-only form from the SQLAlchemy 2.0 sqlite docs ("URI
    # Connections"); the in-URL ``uri=true`` is required for the query
    # string to reach sqlite3 intact.
    return create_engine(
        f"sqlite:///file:{quote(str(resolved))}?mode=ro&uri=true",
        connect_args={"uri": True},
        future=True,
    )
