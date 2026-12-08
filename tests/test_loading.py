"""Pure tests for maicdb.analysis.loading (in-memory sqlite, no artifact).

Every suite state runs these identically — the counts move by this
constant in local, novault, and notag alike. The behaviors pinned are
the helper's contract (ADR-0009): the ORDER BY clause is appended
exactly once, dicts are the default transport, ``row_type`` builds
frozen dataclasses that ignore extra columns and raise loudly on a
missing field, and ``order_by`` is a required argument.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError, dataclass

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from maicdb.analysis.loading import load_rows

_DDL = """
CREATE TABLE demo (
    maicdb_id TEXT PRIMARY KEY,
    label TEXT,
    extra_col INTEGER
)
"""


def _engine_with(*rows: tuple[str, str | None, int]) -> Engine:
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql(_DDL)
        for row in rows:
            conn.exec_driver_sql(
                "INSERT INTO demo VALUES (?, ?, ?)", row
            )
    return engine


@dataclass(frozen=True)
class _Label:
    maicdb_id: str
    label: str | None


@dataclass(frozen=True)
class _Derived:
    """The trends shape: a field derived from several columns."""

    maicdb_id: str
    labels: frozenset[str]


def test_order_by_honored():
    engine = _engine_with(
        ("c", "third", 3), ("a", "first", 1), ("b", "second", 2)
    )
    rows = load_rows(engine, "SELECT * FROM demo", order_by="maicdb_id")
    assert [r["maicdb_id"] for r in rows] == ["a", "b", "c"]


def test_default_transport_is_dicts():
    engine = _engine_with(("a", "alpha", 1))
    rows = load_rows(engine, "SELECT * FROM demo", order_by="maicdb_id")
    assert rows == [{"maicdb_id": "a", "label": "alpha", "extra_col": 1}]


def test_row_type_builds_frozen_dataclasses():
    engine = _engine_with(("a", "alpha", 1))
    rows = load_rows(
        engine,
        "SELECT maicdb_id, label FROM demo",
        order_by="maicdb_id",
        row_type=_Label,
    )
    assert rows == [_Label(maicdb_id="a", label="alpha")]
    with pytest.raises(FrozenInstanceError):
        rows[0].label = "mutated"


def test_missing_field_raises_loudly():
    engine = _engine_with(("a", "alpha", 1))
    with pytest.raises(ValueError, match="label"):
        load_rows(
            engine,
            "SELECT maicdb_id FROM demo",
            order_by="maicdb_id",
            row_type=_Label,
        )


def test_extra_columns_ignored():
    engine = _engine_with(("a", "alpha", 1))
    rows = load_rows(
        engine,
        "SELECT * FROM demo",  # extra_col present, not a field of _Label
        order_by="maicdb_id",
        row_type=_Label,
    )
    assert rows == [_Label(maicdb_id="a", label="alpha")]


def test_order_by_is_required():
    engine = _engine_with(("a", "alpha", 1))
    with pytest.raises(TypeError, match="order_by"):
        load_rows(engine, "SELECT * FROM demo")


def test_empty_result_is_empty_list():
    engine = _engine_with()
    assert load_rows(engine, "SELECT * FROM demo", order_by="maicdb_id") == []


def test_derived_field_pattern_caller_side():
    """The trends shape: dicts from the helper, derived field built here."""
    engine = _engine_with(("a", "alpha", 1), ("b", None, 2))
    out: list[_Derived] = []
    for row in load_rows(
        engine, "SELECT maicdb_id, label FROM demo", order_by="maicdb_id"
    ):
        out.append(
            _Derived(
                maicdb_id=str(row["maicdb_id"]),
                labels=frozenset(
                    v for v in (row["label"],) if v is not None
                ),
            )
        )
    assert out == [
        _Derived(maicdb_id="a", labels=frozenset({"alpha"})),
        _Derived(maicdb_id="b", labels=frozenset()),
    ]
