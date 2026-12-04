"""Loader: map the vault's frozen curation corpus onto the formal schema.

Implements ``docs/loader-mapping.md`` (spec v0.2, all decisions DECIDED
2026-09-01/02; re-targeted to the vault ``data-v1.1`` freeze 2026-11-08,
then to ``data-v1.2`` 2026-11-08 — a zero-row retarget: identical 1125-row
corpus, delta = additive piezo1/piezo2 corroboration artifacts only):
produces ``maicdb.sqlite`` + a byte-stable ``maicdb.sql`` dump + a load
manifest with conservation asserts.

Ports, verbatim where possible, the staging loader's proven transforms
(vault ``tools/db-load/build_staging_db.py``): the 105 pre-authorized unit
conversions, the three-way row routing (960 biophysics / 137 bioactivity /
28 unmapped, incl. the 131 gap-adjudicated migrations), and the
modulator-role dedup with majority-frequency resolution.

Determinism: every row's ``created_at`` is pinned to the freeze epoch
derived from the freeze manifest's ``freeze_date`` (the data-freeze date,
not wall-clock) and insert order follows sorted keys,
so the SQL dump is byte-stable for a given vault state. The ``server_default``
timestamps remain for interactive/ORM use; the loader overrides them.

Vault location, layout, and the freeze contract live in the seam module
:mod:`maicdb.vault` (architecture-review candidate 3, 2026-11-15); this
module keeps the transforms only.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from maicdb.accessions import AccessionGenerator, AccessionPrefix
from maicdb.enums import (
    ActivationMechanism,
    ActivityType,
    CompoundType,
    EntityType,
    Family,
    IndentationUnit,
    PressureUnit,
    SourceDb,
    StructureSource,
    TensionUnit,
)
from maicdb.models import (
    Bioactivity,
    BiophysicsExperiment,
    Channel,
    Compound,
    DbMeta,
    ExternalReference,
    Publication,
    Structure,
    UnmappedMeasurement,
    Variant,
)
from maicdb.database import make_engine, create_all
from maicdb.vault import (DEFAULT_TAG, FrozenVault, LAYERS,
                          load_freeze_manifest, resolve_vault)

__all__ = ["load_vault", "main"]

# ---- Canonical channel identity per layer (vault cross_references JSON where
# ---- available; configs + curated UniProt/master-summary attribution
# ---- otherwise). organism/taxid: canonical species per layer (human for
# ---- mammalian layers, E. coli for mscl/mscs, Arabidopsis for osca).
# ---- protein_name: UniProt recommended protein names for single-accession
# ---- layers and family/subunit names aligned to UniProt for multi-gene layers.
# ---- activation_mechanism: ActivationMechanism per channel (Kefauver et al.
# ---- Nature 2020 master summary: FFL for PIEZO/MscL/MscS/OSCA/K2P, FFF for TMC,
# ---- Hybrid for TRPV4, Disputed for ASIC).
# ---- summary: curated English channel summaries aligned to site/zh-content.json.
CHANNEL_IDENTITY: dict[str, dict] = {
    "piezo1": {
        "organism": "Homo sapiens",
        "taxid": 9606,
        "protein_name": "Piezo-type mechanosensitive ion channel component 1",
        "activation_mechanism": ActivationMechanism.FORCE_FROM_LIPIDS,
        "summary": (
            "Archetypal mammalian mechanically activated non-selective cation "
            "channel gated directly by membrane tension (force-from-lipids "
            "dome mechanism); mediates touch, vascular shear-stress sensing, "
            "lymphatic development, and red blood cell volume regulation."
        ),
    },
    "piezo2": {
        "organism": "Homo sapiens",
        "taxid": 9606,
        # Frozen vault config tools/literature-mining/configs/piezo2.yaml
        # records Q9H5J5 (Protein DOP1A in UniProt); human PIEZO2 is Q9H5I5.
        "uniprot_override": "Q9H5I5",
        "protein_name": "Piezo-type mechanosensitive ion channel component 2",
        "activation_mechanism": ActivationMechanism.FORCE_FROM_LIPIDS,
        "summary": (
            "Second mammalian PIEZO family member, essential for gentle touch, "
            "proprioception, and visceral mechanosensation including bladder "
            "filling; generally considered to gate via the force-from-lipids "
            "dome mechanism like PIEZO1."
        ),
    },
    "trpv4": {
        "organism": "Homo sapiens",
        "taxid": 9606,
        "protein_name": "Transient receptor potential cation channel subfamily V member 4",
        "activation_mechanism": ActivationMechanism.HYBRID,
        "summary": (
            "Polymodal Ca2+-permeable TRP vanilloid cation channel activated "
            "by osmotic, thermal, and mechanical stimuli; its mechanosensitivity "
            "is widely considered hybrid or indirect via cytoskeletal/ECM "
            "tethering and membrane lipids, contributing to osmoregulation "
            "and vascular tone."
        ),
    },
    "asic": {
        "organism": "Homo sapiens",
        "taxid": 9606,
        "protein_name": "Acid-sensing ion channels (ASIC1-4) and ENaC subunits",
        "activation_mechanism": ActivationMechanism.DISPUTED,
        "summary": (
            "Acid-sensing ion channels (DEG/ENaC superfamily) implicated in "
            "mammalian somatosensation and baroreception; whether ASIC/ENaC "
            "subunits are inherently mechanosensitive remains disputed, with "
            "mechanical responses potentially mediated indirectly via "
            "cytoskeletal or ECM coupling."
        ),
    },
    "mscs": {
        "organism": "Escherichia coli",
        "taxid": 562,
        "protein_name": "Small-conductance mechanosensitive channel",
        "activation_mechanism": ActivationMechanism.FORCE_FROM_LIPIDS,
        "summary": (
            "Bacterial small-conductance mechanosensitive channel forming a "
            "homoheptameric osmotic safety valve alongside MscL in "
            "prokaryotes; gated directly by lipid bilayer tension "
            "(force-from-lipids) with voltage-dependent adaptation."
        ),
    },
    "mscl": {
        "organism": "Escherichia coli",
        "taxid": 562,
        "protein_name": "Large-conductance mechanosensitive channel",
        "activation_mechanism": ActivationMechanism.FORCE_FROM_LIPIDS,
        "summary": (
            "Bacterial large-conductance mechanosensitive channel and the "
            "canonical force-from-lipids prototype; homopentameric emergency "
            "osmotic valve that opens a large non-selective pore under high "
            "membrane tension to prevent cell lysis."
        ),
    },
    "osca": {
        "organism": "Arabidopsis thaliana",
        "taxid": 3702,
        "protein_name": "Hyperosmolality-gated calcium-permeable channels (OSCA1.1 / TMEM63A-C)",
        "activation_mechanism": ActivationMechanism.FORCE_FROM_LIPIDS,
        "summary": (
            "Conserved OSCA/TMEM63 family anchored by plant Arabidopsis "
            "OSCA1.1 alongside animal TMEM63A-C orthologs; dimeric "
            "high-threshold osmosensitive and mechanosensitive cation channels "
            "gated by lipid bilayer tension (force-from-lipids)."
        ),
    },
    "tmc": {
        "organism": "Homo sapiens",
        "taxid": 9606,
        "protein_name": "Transmembrane channel-like proteins 1 and 2 (TMC1/TMC2)",
        "activation_mechanism": ActivationMechanism.FORCE_FROM_FILAMENT,
        "summary": (
            "Transmembrane channel-like proteins 1 and 2 (TMC1/TMC2), the "
            "core pore-forming candidates of the inner-ear hair cell "
            "mechano-electrical transduction (MET) complex; gated via "
            "tip-link tension (force-from-filament) for hearing and balance."
        ),
    },
    "tresk": {
        "organism": "Homo sapiens",
        "taxid": 9606,
        "protein_name": "Potassium channel subfamily K member 18",
        "activation_mechanism": ActivationMechanism.FORCE_FROM_LIPIDS,
        "summary": (
            "Two-pore domain potassium (K2P) leak channel (KCNK18) abundantly "
            "expressed in dorsal root ganglion sensory neurons; modulates "
            "background K+ conductance and neuronal excitability with "
            "reported sensitivity to membrane stretch and lipids."
        ),
    },
    "traak": {
        "organism": "Homo sapiens",
        "taxid": 9606,
        "protein_name": "Potassium channel subfamily K member 4",
        "activation_mechanism": ActivationMechanism.FORCE_FROM_LIPIDS,
        "summary": (
            "Mechanosensitive two-pore domain potassium (K2P, KCNK4) leak "
            "channel of the TREK subfamily; directly gated by membrane "
            "tension (force-from-lipids) as well as temperature and "
            "polyunsaturated fatty acids to hyperpolarize excitable membranes."
        ),
    },
    "trek-1": {
        "organism": "Homo sapiens",
        "taxid": 9606,
        "protein_name": "Potassium channel subfamily K member 2",
        "activation_mechanism": ActivationMechanism.FORCE_FROM_LIPIDS,
        "summary": (
            "Mechanosensitive two-pore domain potassium (K2P, KCNK2) leak "
            "channel gated directly by lipid bilayer tension "
            "(force-from-lipids) and modulated by temperature, intracellular "
            "acidosis, and lipids; regulates sensory neuron excitability and "
            "pain signaling."
        ),
    },
    "trek-2": {
        "organism": "Homo sapiens",
        "taxid": 9606,
        "protein_name": "Potassium channel subfamily K member 10",
        "activation_mechanism": ActivationMechanism.FORCE_FROM_LIPIDS,
        "summary": (
            "Mechanosensitive two-pore domain potassium (K2P, KCNK10) leak "
            "channel closely related to TREK-1; gated directly by membrane "
            "tension (force-from-lipids) with complementary tissue "
            "distribution and pharmacological sensitivity in sensory neurons."
        ),
    },
}

# ---- config family string → Family enum (extraction granularity groups
# ---- MscL+MscS and expands DEG/ENaC / TRPV to the formal family names).
FAMILY_MAP = {
    "piezo": Family.PIEZO,
    "TRPV": Family.TRP,
    "K2P": Family.K2P,
    "OSCA/TMEM63": Family.OSCA_TMEM63,
    "MscL": Family.MSCL_MSCS,
    "MscS": Family.MSCL_MSCS,
    "TMC": Family.TMC,
    "DEG/ENaC": Family.DEG_ENaC_ASIC,
}

# ---- Pre-authorized unit conversions (vault staging loader, verbatim port).
# ---- Hook: "REPORTED UNIT IS <UNIT>" anywhere in extractor_note (mid-note
# ---- hooks legal — asic as-printed prefixes; F-042 lesson: no start anchor).
PREAUTHORIZED_CONVERSIONS = {
    "NANOSIEMENS": (1000.0, "nS→pS"),
    "S": (1000.0, "s→ms"),
    "SECONDS": (1000.0, "s→ms"),
    "MINUTES": (60000.0, "min→ms"),
    "MIN": (60000.0, "min→ms"),
    "MICROSECONDS": (0.001, "µs→ms"),
    "MILLIMOLAR": (1e6, "mM→nM"),
}
_REPORTED_UNIT_RE = re.compile(r"REPORTED UNIT IS ([A-Z]+)")

# ---- modulator_role → CompoundType (formal vocabulary; antagonist maps to
# ---- the direct enum member ANTAGONIST — exact staging parity, no deviation).
ROLE_TO_COMPOUND_TYPE = {
    "agonist": CompoundType.ACTIVATOR,
    "antagonist": CompoundType.ANTAGONIST,
    "blocker": CompoundType.INHIBITOR_BLOCKER,
    "potentiator": CompoundType.POTENTIATOR,
}
MODULATOR_ROLE_ENUM = {"agonist", "antagonist", "blocker", "potentiator",
                       "inhibitor", "activator", "potentiator"}

# ---- Normal routing: parameter_kind → (card value column, unit column).
KIND_TO_CARD = {
    "conductance": ("conductance_ps", None),
    "reversal_potential": ("reversal_potential_mv", None),
    "p50": ("p50_value", "p50_unit"),
    "t50": ("t50_value", "t50_unit"),
    "x50": ("x50_value", "x50_unit"),
    "tau_act": ("tau_act_ms", None),
    "tau_inact": ("tau_inact_ms", None),
    "tau_deact": ("tau_deact_ms", None),
    "hill_slope": ("slope", "slope_unit"),
    "delta_p50": ("delta_p50_value", "delta_p50_unit"),
    "iv_relation": ("iv_relation", None),  # value is the enum NAME string
}
UNIT_ENUMS = {
    "p50_unit": PressureUnit, "t50_unit": TensionUnit, "x50_unit": IndentationUnit,
    "delta_p50_unit": PressureUnit,
}

# ---- Gap-adjudicated migrations (vault staging GAP_MIGRATIONS, formal column
# ---- names; the 131 corpus rows the curation phase adjudicated INTO
# ---- biophysics). delta_p50-kind gap rows are TMC nm displacement drifts —
# ---- they land in the threshold-fold-shift pair, NOT the card delta columns.
GAP_MIGRATIONS = {
    "ion_selectivity_ratio": ("ion_selectivity_ratio", None),
    "ca_permeability": ("ca_permeability", None),
    "thermal_threshold": ("thermal_threshold_c", None),
    "macroscopic_rise_time": ("macroscopic_rise_time_ms", None),
    "threshold_fold_shift": ("threshold_fold_shift_value", "threshold_fold_shift_unit"),
    "delta_p50": ("threshold_fold_shift_value", "threshold_fold_shift_unit"),
    "osmotic_threshold": ("osmotic_threshold_value", "osmotic_threshold_unit"),
}

# ---- Adjudicated-kept gap rows: the KEEP rulings, verbatim from the
# ---- staging adjudication table (adjudication labels are load-bearing).
# ---- 16 rulings at data-v1.0; v1.1 adds 12 (2026-11-07 Duru proteoliposome
# ---- first-opening thresholds mmHg/mN/m + pN/nm as-printed; 2026-11-08
# ---- batch-3 open_probability Po ×5) → 28 KEEP rows at data-v1.1.
# ---- Unit strings are load-bearing keys, staging parity: "mm Hg" (spaced) =
# ---- the v1.0-era in-vivo phenotype thresholds; "mmHg"/"mN/m"/"pN/nm" (v1.1,
# ---- Duru) = proteoliposome first-opening thresholds — same kind, different
# ---- semantics; a future paper reporting liposome thresholds spaced MUST
# ---- extend this table, never reuse the in-vivo label.
GAP_KEEPS = {
    ("ion_selectivity_ratio", "mV/decade"):
        "KEEP: kind-borrowed (Erev-vs-[K+] slope in mV/decade, not a ratio)",
    ("pressure_threshold", "mm Hg"):
        "KEEP: in-vivo behavioral/neural phenotype (not a channel parameter)",
    ("pressure_threshold", "nN/um2"):
        "KEEP: in-situ stress midpoint (adjudicated 2026-08-21: "
        "reserve p50 for patch-clamp midpoints)",
    ("pressure_threshold", "µm"):
        "KEEP: first-response detection threshold (not a midpoint)",
    ("pressure_threshold", "mmHg"):
        "KEEP: proteoliposome first-opening pressure threshold "
        "(not a midpoint; p50 column owns Boltzmann midpoints)",
    ("pressure_threshold", "mN/m"):
        "KEEP: proteoliposome first-opening tension threshold "
        "(not a midpoint; t50 column owns tension midpoints)",
    ("pressure_threshold", "pN/nm"):
        "KEEP: proteoliposome first-opening tension threshold, as-printed "
        "spelling (1 pN/nm = 1 mN/m exact equivalence, no conversion; "
        "not a midpoint)",
    ("block_voltage", "mV"):
        "KEEP: niche permeation metric (blocker V50, not a reversal potential)",
    ("block_voltage", ""):
        "KEEP: Woodhull electrical distance delta (dimensionless)",
    ("open_probability", ""):
        "KEEP: channel/resting open probability Po (dimensionless 0..1 "
        "fraction, not a midpoint or threshold)",
    ("x50", "nm"):
        "KEEP: demoted-contested (combined TRPV4+PIEZO1 current, not channel-isolated)",
    ("tau_act", "ms"):
        "KEEP: demoted-contested (direct gating contested)",
}


def _f(cell: str | None) -> float | None:
    """Numeric cell: empty/range/composite text → None (original preserved
    in as-reported / experiment_label; no guessing — staging rule, verbatim)."""
    cell = (cell or "").strip()
    if not cell:
        return None
    try:
        return float(cell)
    except ValueError:
        return None


def _s(cell: str | None) -> str | None:
    return (cell or "").strip() or None


def _convert(r: dict) -> tuple[float | None, float | None, bool]:
    """Pre-authorized conversion: (value, error, converted?). value and error
    co-scale; as-reported originals are kept verbatim by the caller."""
    m = _REPORTED_UNIT_RE.search(r.get("extractor_note") or "")
    v = _f(r["value"])
    e = _f(r.get("error", ""))
    if not m or v is None:
        return v, e, False
    factor, _label = PREAUTHORIZED_CONVERSIONS[m.group(1)]
    return round(v * factor, 6), (round(e * factor, 6) if e is not None else None), True


def _parse_short_mutation(hg: str) -> tuple[int | None, str | None, str | None]:
    """'A1988V' → (1988, 'A', 'V'); anything else → (None, None, None)."""
    # strict substitution form only (single-letter AA ref/alt): 'A1988V' parses;
    # 'E756del' / complex HGVS → (None, None, None), stored verbatim regardless
    m = re.fullmatch(r"([A-Za-z])(\d+)([A-Za-z])", hg or "")
    if not m:
        return None, None, None
    return int(m.group(2)), m.group(1), m.group(3)


def _experiment_label(r: dict) -> str | None:
    """Lossless verbatim context for columns the card does not carry
    (stimulus_detail/value/unit + modulator context + unparseable temp/ph).
    No parsing, no interpretation — concatenation with | separators."""
    parts = []
    if _s(r.get("stimulus_detail")):
        parts.append(_s(r.get("stimulus_detail")))
    if _s(r.get("stimulus_value")):
        parts.append(f"STIMULUS: {r['stimulus_value'].strip()}"
                     f"{(' ' + r['stimulus_value_unit'].strip()) if _s(r.get('stimulus_value_unit')) else ''}")
    name, role = _s(r.get("modulator_name")), _s(r.get("modulator_role"))
    if name:
        conc = _s(r.get("modulator_concentration"))
        conc_u = _s(r.get("modulator_conc_unit"))
        ctx = f"MODULATOR: {name}" + (f" ({role})" if role else "")
        if conc:
            ctx += f" {conc}{(' ' + conc_u) if conc_u else ''}"
        parts.append(ctx)
    if _s(r.get("temperature_c")) and _f(r.get("temperature_c")) is None:
        parts.append(f"TEMPERATURE-AS-REPORTED: {r['temperature_c'].strip()}")
    if _s(r.get("ph")) and _f(r.get("ph")) is None:
        parts.append(f"PH-AS-REPORTED: {r['ph'].strip()}")
    return " | ".join(parts) or None


# --------------------------------------------------------------------------- #
# Vault access (discovery, layout, freeze contract, corpus reads) lives in
# :mod:`maicdb.vault` — the seam module (architecture-review candidate 3,
# 2026-11-15). This module keeps the transforms only.
# --------------------------------------------------------------------------- #

# --------------------------------------------------------------------------- #
# Load
# --------------------------------------------------------------------------- #
def load_vault(vault: Path, out_sqlite: Path,
               require_tag: str | None = DEFAULT_TAG,
               manifest_path: Path | None = None,
               freeze_manifest_path: Path | None = None) -> dict:
    """Load the vault corpus into the formal schema. Returns the manifest.

    The freeze identity comes from the code-side freeze manifest
    (``db/freeze-manifest.json``, ADR-0007): the freeze date, schema
    version, tag, and conservation counts the load is asserted against.
    ``require_tag`` defaults to the manifest's tag (the ``DEFAULT_TAG``
    sentinel); ``None`` skips freeze enforcement; a string overrides.
    """
    fm, fm_sha = load_freeze_manifest(freeze_manifest_path)
    if require_tag is DEFAULT_TAG:
        require_tag = fm["freeze_tag"]
    frozen = FrozenVault(vault, require_tag,
                         freeze_manifest=fm if require_tag else None)
    frozen.verify()
    # The freeze point is fm["vault_head"] (the tag's commit), never the
    # loading checkout's HEAD: checkouts of the same tag may sit on
    # report-only descendant commits, and recording HEAD here would make
    # the artifacts drift per checkout while the freeze is unchanged.
    freeze_head = fm["vault_head"]
    freeze_epoch = datetime.combine(date.fromisoformat(fm["freeze_date"]),
                                    datetime.min.time())
    freeze_date = freeze_epoch.date()
    schema_version = fm["schema_version"]
    rows = frozen.measurements()
    cfgs = frozen.configs()
    zotero = frozen.zotero_authors()
    manifest: dict = {
        "vault_head": freeze_head, "freeze_tag": require_tag or "(none)",
        "schema_version": schema_version, "counts": {}, "disclosures": [],
        "freeze_manifest_sha256": fm_sha,
    }
    acc = AccessionGenerator()

    if out_sqlite.exists():
        out_sqlite.unlink()  # the loader owns its output — always a fresh load
    engine = make_engine(f"sqlite:///{out_sqlite}", echo=False)
    create_all(engine)
    with Session(engine) as s:
        # ---- publication (205; DOI dedup; first-seen title; Zotero authors) --
        pubs: dict[str, Publication] = {}
        title_variants: Counter = Counter()
        for r in rows:
            doi = r["doi"]
            if doi in pubs:
                if r.get("title") and r["title"] != pubs[doi].title:
                    title_variants[doi] += 1
                continue
            zot = zotero.get(doi.lower())
            if zot is None:
                authors = [r["first_author"]] if _s(r.get("first_author")) else None
            else:
                authors = zot
            pubs[doi] = Publication(
                doi=doi, pmid=int(r["pmid"]) if str(r.get("pmid") or "").isdigit() else None,
                title=_s(r.get("title")), journal=_s(r.get("journal")),
                year=int(r["publication_year"]) if str(r.get("publication_year") or "").isdigit() else None,
                authors=authors, created_at=freeze_epoch)
            s.add(pubs[doi])
        manifest["counts"]["publication"] = len(pubs)
        manifest["disclosures"].append(
            f"authors: {sum(1 for p in pubs.values() if p.authors and len(p.authors) > 1)} "
            "publications Zotero-enriched; first_author-only fallback for the rest")
        if title_variants:
            manifest["disclosures"].append(
                f"publication title variants (first-seen kept): {len(title_variants)} DOIs")

        # ---- channel (12; one row per layer; osca = one family row) ----------
        channels: dict[str, Channel] = {}
        xref_rows: list[ExternalReference] = []
        xref_json = frozen.piezo1_cross_references_json
        piezo1_xref = json.loads(xref_json.read_text(encoding="utf-8")) if xref_json.exists() else {}
        for layer in LAYERS:
            p = cfgs[layer]["protein"]
            ident = CHANNEL_IDENTITY[layer]
            uni = (p.get("uniprot") or "").strip()
            try:
                family = FAMILY_MAP[p["family"]]
            except KeyError:
                raise ValueError(
                    f"config family {p['family']!r} ({layer}) not in FAMILY_MAP — "
                    "extend the map explicitly")
            aliases = list(p.get("aliases") or [])
            extra: dict = {}
            if layer == "piezo1" and piezo1_xref:
                # cross_references JSON is the richer identity source for piezo1
                extra = dict(ncbi_gene_id=piezo1_xref.get("ncbi_gene_id"),
                             sequence_length=piezo1_xref.get("sequence_length"))
                aliases = list(piezo1_xref.get("gene_aliases") or aliases)
            if ident.get("uniprot_override") and uni != ident["uniprot_override"]:
                manifest["disclosures"].append(
                    f"channel {layer}: uniprot_accession overridden from vault "
                    f"config {uni!r} to {ident['uniprot_override']!r}")
                uni = ident["uniprot_override"]
            if layer == "osca":
                # DECIDED §6.2: one family row; the four accessions → xrefs.
                for a in [u for u in uni.split("/") if u]:
                    xref_rows.append(ExternalReference(
                        entity_type=EntityType.CHANNEL, entity_id=None,  # patched post-flush
                        source_db=SourceDb.UNIPROT, external_id=a,
                        created_at=freeze_epoch))
                uni = None
            ch = Channel(
                maicdb_id=acc.next(AccessionPrefix.CHANNEL),
                gene_symbol=p["gene_symbol"], gene_aliases=aliases or None,
                uniprot_accession=uni or None,
                protein_name=ident["protein_name"],
                organism=ident["organism"], organism_taxid=ident["taxid"],
                family=family,
                activation_mechanism=ident["activation_mechanism"],
                ortholog_group=p["gene_symbol"].upper(),
                summary=ident["summary"],
                source_db=SourceDb.UNIPROT, collected_date=freeze_date,
                publication_id=None, created_at=freeze_epoch, **extra)
            s.add(ch)
            channels[layer] = ch
            if layer == "piezo1" and piezo1_xref:
                for key, sdb in (("chembl_target_human", SourceDb.CHEMBL_TARGET),
                                 ("chembl_target_mouse", SourceDb.CHEMBL_TARGET)):
                    if piezo1_xref.get(key):
                        xref_rows.append(ExternalReference(
                            entity_type=EntityType.CHANNEL, entity_id=None,
                            source_db=sdb, external_id=piezo1_xref[key],
                            created_at=freeze_epoch))
        s.flush()
        for x in xref_rows:  # patch entity_id now that channels have ids
            ch = channels["piezo1"] if x.source_db == SourceDb.CHEMBL_TARGET else channels["osca"]
            x.entity_id = ch.id
            s.add(x)
        manifest["counts"]["channel"] = len(channels)
        manifest["counts"]["external_reference"] = len(xref_rows)

        # ---- compound (85; modulator_name dedup; majority role; descriptors) -
        roles: dict[str, Counter] = {}
        unroled_activity_names: set[str] = set()
        for r in rows:
            name, role = _s(r.get("modulator_name")), _s(r.get("modulator_role"))
            if not name:
                continue
            if role in MODULATOR_ROLE_ENUM:
                roles.setdefault(name, Counter())[role] += 1
            elif r["db_target_table"] == "bioactivity":
                # bioactivity rows MUST link a compound (NOT NULL) — unroled
                # modulators (e.g. the silica-nanoparticle family) still get a
                # compound row, typed UNCLASSIFIED, disclosed in the manifest
                unroled_activity_names.add(name)
        for name in unroled_activity_names:
            roles.setdefault(name, Counter())
        joining = {n.lower() for n in roles}
        descriptors = _read_piezo1_compound_descriptors(
            frozen.piezo1_compound_properties_csv, joining)
        compounds: dict[str, Compound] = {}
        used_inchikeys: set[str] = set()
        for name in sorted(roles):
            cnt = roles[name]
            winner = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if cnt else None
            ctype = ROLE_TO_COMPOUND_TYPE.get(winner, CompoundType.UNCLASSIFIED) if winner \
                else CompoundType.UNCLASSIFIED
            d = descriptors.get(name.lower(), {})
            if d.get("inchikey") and d["inchikey"] in used_inchikeys:
                # case-variant corpus names can share one descriptor row —
                # the UNIQUE key stays with the first (alphabetical) name
                d = {**d, "inchikey": None}
                manifest["disclosures"].append(
                    f"compound {name!r}: InChIKey already used by an earlier "
                    "case-variant name — descriptor key withheld")
            if d.get("inchikey"):
                used_inchikeys.add(d["inchikey"])
            compounds[name] = Compound(
                maicdb_id=acc.next(AccessionPrefix.COMPOUND),
                name=name, compound_type=ctype,
                smiles=d.get("smiles"), inchikey=d.get("inchikey"),
                molecular_weight=d.get("mw"), clogp=d.get("logp"),
                tpsa=d.get("tpsa"), hbd=d.get("hbd"), hba=d.get("hba"),
                rotatable_bonds=d.get("rotb"), aromatic_rings=d.get("rings"),
                heavy_atoms=d.get("heavy"), source=d.get("source"),
                lipinski_pass=d.get("lipinski"), veber_pass=d.get("veber"),
                is_duplicate=d.get("duplicate"),
                source_db=SourceDb.LITERATURE, collected_date=freeze_date,
                created_at=freeze_epoch)
            s.add(compounds[name])
        s.flush()
        manifest["counts"]["compound"] = len(compounds)
        if unroled_activity_names:
            manifest["disclosures"].append(
                f"unroled bioactivity modulators typed UNCLASSIFIED: "
                f"{sorted(unroled_activity_names)}")
        manifest["disclosures"].append(
            f"compound descriptors: {sum(1 for c in compounds.values() if c.inchikey)} / "
            f"{len(compounds)} carry InChIKey (piezo1 compounds descriptor CSV, name join; duplicate keys awarded to corpus-joining names)")

        # ---- variant (125; hgvs_short dedup) ---------------------------------
        variants: dict[str, Variant] = {}
        for r in sorted(rows, key=lambda x: x["measurement_id"]):
            hg = _s(r.get("variant_hgvs_short"))
            if hg and hg not in variants:
                pos, ref, alt = _parse_short_mutation(hg)
                variants[hg] = Variant(
                    maicdb_id=acc.next(AccessionPrefix.VARIANT),
                    channel_id=channels[r["source_layer"]].id,
                    mutation_short=hg, position=pos, ref_aa=ref, alt_aa=alt,
                    source_db=SourceDb.LITERATURE, collected_date=freeze_date,
                    created_at=freeze_epoch)
                s.add(variants[hg])
        s.flush()
        manifest["counts"]["variant"] = len(variants)

        # ---- structure (12; piezo1 only) --------------------------------------
        st_csv = frozen.piezo1_structures_csv
        n_struct = 0
        if st_csv.exists():
            st_pubs: dict[str, Publication] = {}
            pending_links: list[tuple[Structure, str | None]] = []
            with st_csv.open(newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    pub_doi = None
                    raw = frozen.piezo1_structure_detail(r["PDB_ID"])
                    if raw.exists():
                        cit = (json.loads(raw.read_text(encoding="utf-8"))
                               .get("citation") or [{}])[0]
                        doi = _s(cit.get("pdbx_database_id_DOI"))
                        if doi:
                            pub_doi = doi
                            if doi in pubs:
                                pass  # already known from extraction rows
                            elif doi not in st_pubs:
                                pmid = cit.get("pdbx_database_id_PubMed")
                                st_pubs[doi] = Publication(
                                    doi=doi,
                                    title=(_s(cit.get("title") or "") or None) and _s(cit.get("title") or "").rstrip("."),
                                    journal=_s(cit.get("journal_abbrev")),
                                    year=int(str(cit.get("year"))) if str(cit.get("year") or "").isdigit() else None,
                                    authors=[f"{a.split(',')[0]} {a.split(',')[1].strip()[0]}"
                                             .strip() if "," in a else a
                                             for a in (cit.get("rcsb_authors") or [])] or None,
                                    pmid=int(pmid) if str(pmid or "").isdigit() else None,
                                    created_at=freeze_epoch)
                                s.add(st_pubs[doi])
                    st = Structure(
                        maicdb_id=acc.next(AccessionPrefix.STRUCTURE),
                        channel_id=channels["piezo1"].id,
                        pdb_id=r["PDB_ID"], structure_source=StructureSource.PDB,
                        title=_s(r.get("Title")), method=_s(r.get("Method")),
                        resolution_a=_f(r.get("Resolution_A")),
                        organism=_s(r.get("Organism")),
                        num_chains=int(r["Num_Chains"]) if str(r.get("Num_Chains") or "").isdigit() else None,
                        has_inhibitor=r.get("Has_Inhibitor", "").strip().lower() == "true",
                        source_db=SourceDb.PDB, collected_date=freeze_date,
                        created_at=freeze_epoch)
                    s.add(st)
                    pending_links.append((st, pub_doi))
                    n_struct += 1
            # publication.id exists only after flush — patch links post-flush
            # (same pattern as the external_reference block; the r1 gate
            # caught the constructor-time-id NULL bug here)
            s.flush()
            linked = 0
            for st, doi in pending_links:
                pub = pubs.get(doi) or st_pubs.get(doi)
                if pub is not None and pub.id is not None:
                    st.publication_id = pub.id
                    linked += 1
            manifest["counts"]["structure_publication_links"] = linked
            if linked < 8:  # 10 of 12 raw citations carry a DOI
                raise AssertionError(
                    f"structure→publication linkage suspiciously low: {linked}/12")
            manifest["counts"]["publication"] += len(st_pubs) - sum(
                1 for d in st_pubs if d in pubs)  # net new structure-only pubs
            pubs.update(st_pubs)
        manifest["counts"]["structure"] = n_struct

        # ---- facts -------------------------------------------------------------
        def variant_id(r: dict) -> int | None:
            hg = _s(r.get("variant_hgvs_short"))
            return variants[hg].id if hg and hg in variants else None

        def common(r: dict, obj) -> None:
            obj.measurement_id = r["measurement_id"]
            obj.evidence_quote = r["evidence_quote"]
            obj.evidence_location = _s(r.get("evidence_location"))
            obj.confidence = _s(r.get("confidence"))
            obj.extractor_note = _s(r.get("extractor_note"))
            obj.condition_key = _s(r.get("condition_key"))
            obj.n = _s(r.get("n"))

        def mimic(r: dict, obj) -> None:
            obj.recording_mode = _s(r.get("recording_mode"))
            obj.stimulus_type = _s(r.get("stimulus_type"))
            obj.expression_system = _s(r.get("expression_system"))
            obj.cell_type = _s(r.get("cell_type"))
            obj.temperature_c = _f(r.get("temperature_c"))
            obj.ph = _f(r.get("ph"))
            obj.bath_solution = _s(r.get("bath_solution"))
            obj.pipette_solution = _s(r.get("pipette_solution"))
            obj.holding_potential_mv = _f(r.get("holding_potential_mv"))

        counts = Counter()
        for r in sorted(rows, key=lambda x: x["measurement_id"]):
            table = r["db_target_table"]
            ch = channels[r["source_layer"]]
            if table == "biophysics_experiment":
                counts["biophysics"] += 1
                bx = BiophysicsExperiment(
                    maicdb_id=acc.next(AccessionPrefix.BIOPHYSICS_EXPERIMENT),
                    channel_id=ch.id, variant_id=variant_id(r),
                    parameter_set=_s(r.get("db_parameter_set")),
                    experiment_label=_experiment_label(r),
                    source_db=SourceDb.LITERATURE, collected_date=freeze_date,
                    publication_id=pubs[r["doi"]].id, created_at=freeze_epoch)
                common(r, bx)
                mimic(r, bx)
                _route_biophysics(r, bx)
                s.add(bx)
            elif table == "bioactivity":
                counts["bioactivity"] += 1
                name = _s(r.get("modulator_name"))
                value, _e, _c = _convert(r)
                at = (r.get("activity_type") or r["parameter_kind"].upper()).strip()
                activity_type = (ActivityType[at] if at in ActivityType.__members__
                                 else ActivityType(at))  # name lookup first (KI=Ki)
                ba = Bioactivity(
                    maicdb_id=acc.next(AccessionPrefix.BIOACTIVITY),
                    compound_id=compounds[name].id if name and name in compounds else None,
                    channel_id=ch.id,
                    activity_type=activity_type,
                    activity_value=value, activity_units=_s(r.get("unit")),
                    relation=_s(r.get("value_relation")),
                    assay_description=" | ".join(filter(None, [_s(r.get("parameter_label")), _s(r.get("stimulus_detail"))])),
                    source_db=SourceDb.LITERATURE, collected_date=freeze_date,
                    publication_id=pubs[r["doi"]].id, created_at=freeze_epoch)
                common(r, ba)
                s.add(ba)
            elif table == "schema_gap":
                kind, unit = r["parameter_kind"], (r.get("unit") or "").strip()
                if (kind, unit) in GAP_KEEPS:  # exceptions FIRST — staging checks
                    # the mV/decade kind-borrowing INSIDE the migration branch
                    counts["unmapped"] += 1
                    s.add(UnmappedMeasurement(
                        maicdb_id=acc.next(AccessionPrefix.UNMAPPED_MEASUREMENT),
                        channel_id=ch.id, parameter_kind=kind,
                        value=_f(r["value"]), unit=unit or None,
                        adjudication=GAP_KEEPS[(kind, unit)],
                        source_db=SourceDb.LITERATURE, collected_date=freeze_date,
                        publication_id=pubs[r["doi"]].id, created_at=freeze_epoch,
                        **{"measurement_id": r["measurement_id"],
                           "evidence_quote": r["evidence_quote"],
                           "evidence_location": _s(r.get("evidence_location")),
                           "confidence": _s(r.get("confidence")),
                           "extractor_note": _s(r.get("extractor_note")),
                           "condition_key": _s(r.get("condition_key")),
                           "n": _s(r.get("n"))}))
                elif kind in GAP_MIGRATIONS:
                    counts["biophysics"] += 1
                    bx = BiophysicsExperiment(
                        maicdb_id=acc.next(AccessionPrefix.BIOPHYSICS_EXPERIMENT),
                        channel_id=ch.id, variant_id=variant_id(r),
                        parameter_set=_s(r.get("db_parameter_set")),
                        experiment_label=_experiment_label(r),
                        source_db=SourceDb.LITERATURE, collected_date=freeze_date,
                        publication_id=pubs[r["doi"]].id, created_at=freeze_epoch)
                    common(r, bx)
                    mimic(r, bx)
                    _route_gap_migration(r, bx)
                    s.add(bx)
                else:
                    raise ValueError(
                        f"unadjudicated gap combination: {r['measurement_id']} "
                        f"kind={kind!r} unit={unit!r}")
            else:
                raise ValueError(f"unknown db_target_table {table!r} in {r['measurement_id']}")
        for k in ("biophysics", "bioactivity", "unmapped"):
            manifest["counts"][k] = counts[k]
        manifest["disclosures"].append(
            "ratio_direction NULL this load: staging's 70 classified direction "
            "values (note/web/machine provenance) were not ported — parse "
            "deferred post-v1.0 (direction survives in the CSV parameter_label)")
        manifest["counts"]["unit_conversions"] = sum(
            1 for r in rows if _REPORTED_UNIT_RE.search(r.get("extractor_note") or ""))

        # ---- db_meta ------------------------------------------------------------
        for k, v in (("schema_version", schema_version), ("license", "CC-BY-4.0"),
                     ("release_date", freeze_date.isoformat()),
                     ("mimic_standard_version", "v0.1-draft (MAICDB_Schema_Design §4.3)"),
                     ("data_freeze_tag", f"{fm['freeze_tag']}@{freeze_head[:12]}"),
                     ("vault_repository", "Lilong-Dong-Lab/Project_DataBase_MAICDB")):
            s.add(DbMeta(key=k, value=v))
        s.commit()

    # ---- conservation asserts (spec §4) ------------------------------------
    # The corpus identity is DECLARED by the freeze manifest (ADR-0007) and
    # the loader verifies the load against the declaration. Current
    # data-v1.1 calibers: 1125 rows = 960 biophysics (829 normal-route + 131
    # gap-adjudicated migrations) + 137 bioactivity + 28 unmapped (KEEP
    # rows; v1.0 was 1100 = 948 + 136 + 16).
    # counts may be absent in the preliminary manifest the generation
    # script dry-loads against (write-freeze-manifest.py phase 2)
    for table, want in (fm.get("counts") or {}).items():
        got = manifest["counts"][table]
        if got != want:
            raise AssertionError(f"conservation: {table} = {got}, expected {want}")
    total = sum(manifest["counts"][t] for t in ("biophysics", "bioactivity", "unmapped"))
    if total != fm["rows_total"] or len(rows) != fm["rows_total"]:
        raise AssertionError(
            f"conservation: facts {total} (want {fm['rows_total']}); "
            f"rows read {len(rows)} (want {fm['rows_total']})")

    # ---- deterministic SQL dump ---------------------------------------------
    out_sql = out_sqlite.with_suffix(".sql")
    import sqlite3
    conn = sqlite3.connect(out_sqlite)
    lines = list(conn.iterdump())
    conn.close()
    # SQLite emits the CREATE [UNIQUE] INDEX block in nondeterministic order
    # across connections — sort it for a byte-stable dump (indexes are
    # order-independent).
    idx = [i for i, ln in enumerate(lines) if ln.startswith("CREATE " ) and " INDEX " in ln]
    if idx:
        block = sorted(lines[idx[0]: idx[-1] + 1])
        lines[idx[0]: idx[-1] + 1] = block
    dump = "\n".join(lines)
    out_sql.write_text(dump + "\n", encoding="utf-8", newline="\n")
    manifest["dump"] = str(out_sql)
    if manifest_path:
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
    return manifest


def _route_biophysics(r: dict, bx: BiophysicsExperiment) -> None:
    """Normal routing (KIND_TO_CARD) + conversions + as-reported pair."""
    kind = r["parameter_kind"]
    col, unit_col = KIND_TO_CARD[kind]
    value, _error, converted = _convert(r)
    bx.value_as_reported = _s(r.get("value"))
    bx.unit_as_reported = _s(r.get("unit"))
    if _s(r.get("error")):
        # the formal card carries no error column — preserve the as-printed
        # precision losslessly via experiment_label (established pattern for
        # card-less columns; promotable to a typed column post-v1.0)
        lab = f"ERROR-AS-REPORTED: {r['error'].strip()}"
        etype = _s(r.get("error_type"))
        bx.experiment_label = f"{bx.experiment_label} | {lab}{f' ({etype})' if etype else ''}" if bx.experiment_label else lab
    if kind == "iv_relation":
        setattr(bx, col, r["value"].strip())  # NAME string, no numeric path
        return
    setattr(bx, col, value)
    if unit_col and _s(r.get("unit_db")):
        setattr(bx, unit_col, UNIT_ENUMS[unit_col](_s(r["unit_db"])))
    # converted error co-scale has no typed home either; the as-reported pair
    # preserves the original value and the hook in extractor_note makes the
    # conversion re-derivable. The conversion tally lands in the manifest.


def _route_gap_migration(r: dict, bx: BiophysicsExperiment) -> None:
    """Gap-adjudicated migration routing (GAP_MIGRATIONS, staging parity)."""
    kind, unit = r["parameter_kind"], (r.get("unit") or "").strip()
    val_col, unit_col = GAP_MIGRATIONS[kind]
    value = _f(r["value"])
    if kind == "macroscopic_rise_time" and unit == "s":
        value = round(value * 1000.0, 6)  # adjudicated s→ms channel
    setattr(bx, val_col, value)
    if unit_col and unit:
        setattr(bx, unit_col, unit)
    bx.value_as_reported = _s(r.get("value"))
    bx.unit_as_reported = unit or None


def _read_piezo1_compound_descriptors(csv_path: Path,
                                      joining_names: set[str] | None = None) -> dict[str, dict]:
    """piezo1 compounds CSV → name-normalized descriptor dict (lower-case join).

    The CSV carries duplicate InChIKeys under alias rows (CHEMBL-id names)
    that never join a corpus modulator — among rows sharing a key, the name
    that JOINS a corpus modulator keeps it (r1-gate MINOR-3: first-row-wins
    starved Yoda1/Jedi1/Jedi2 of their keys)."""
    joining = joining_names or set()
    p = csv_path
    raw_rows: list[tuple[str, dict]] = []
    if p.exists():
        with p.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                name = (r.get("Name") or "").strip().lower()
                if not name:
                    continue
                def _i(key): return int(r[key]) if str(r.get(key) or "").strip().lstrip("-").isdigit() else None
                raw_rows.append((name, {
                    "smiles": _s(r.get("SMILES")), "inchikey": _s(r.get("InChIKey")),
                "mw": _f(r.get("MW")), "logp": _f(r.get("LogP")), "tpsa": _f(r.get("TPSA")),
                "hbd": _i("HBD"), "hba": _i("HBA"), "rotb": _i("RotBonds"),
                "rings": _i("AromaticRings"), "heavy": _i("HeavyAtoms"),
                "source": _s(r.get("Source")) or None,
                    "lipinski": _bool(r.get("Lipinski_Pass")), "veber": _bool(r.get("Verber_Pass")) or _bool(r.get("Veber_Pass")),
                    "duplicate": _bool(r.get("Duplicate")),
                }))
    out: dict[str, dict] = {}
    # group rows sharing an InChIKey; the group's joining member (else the
    # first) keeps the UNIQUE key, the others get None
    key_groups: dict[str, list[str]] = {}
    for name, d in raw_rows:
        if d.get("inchikey"):
            key_groups.setdefault(d["inchikey"], []).append(name)
    winner_of: dict[str, str] = {}
    for key, names in key_groups.items():
        joiners = [n for n in names if n in joining]
        winner_of[key] = sorted(joiners)[0] if joiners else sorted(names)[0]
    for name, d in raw_rows:
        k = d.get("inchikey")
        if k and winner_of.get(k) != name:
            d = {**d, "inchikey": None}
        out[name] = d
    return out


def _bool(cell: str | None) -> bool | None:
    v = (cell or "").strip().lower()
    if v == "true":
        return True
    if v == "false":
        return False
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Load the vault's frozen curation corpus into the formal schema")
    ap.add_argument("--vault", type=Path, default=None,
                    help="vault repo checkout path (default: $MAICDB_VAULT, "
                         "else the sibling checkout next to this repo)")
    ap.add_argument("--require-tag", default=DEFAULT_TAG,
                    help="freeze tag HEAD must point at "
                         "(default: the freeze manifest's freeze_tag; '' disables)")
    ap.add_argument("-o", "--output", type=Path, default=Path("maicdb.sqlite"))
    ap.add_argument("--manifest", type=Path, default=None, help="write load manifest JSON here")
    args = ap.parse_args()
    manifest = load_vault(resolve_vault(args.vault), args.output,
                          require_tag=None if args.require_tag == "" else args.require_tag,
                          manifest_path=args.manifest)
    print(json.dumps(manifest["counts"], ensure_ascii=False))
    print(f"dump: {manifest['dump']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
