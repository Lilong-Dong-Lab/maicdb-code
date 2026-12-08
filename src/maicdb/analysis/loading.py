"""Deterministic row loading for the analysis layer (ADR-0009).

Vocabulary (defined here, candidate-4 pattern — no GLOSSARY.md):

* **Load helper** — this module's ``load_rows``: the one place in the
  analysis layer that owns the connection, the execution, and the row
  transport of a row-loading SELECT.
* **Deterministic order** — every load names its ``order_by`` clause
  explicitly; the helper appends it to the statement. A
  nondeterministic load is a visible argument, never a silent habit:
  the parameter is required and has no default.

Mechanics only: connection, execution, ordering, transport. No unit
conversion, no sign handling, no ``n`` parsing, no exclusions —
semantics stay in the module builders (harmonization owns conversions;
candidate 2). Single-value ``scalar_one()``/``.one()`` reads are exempt
— they are not row loads.

Import direction: analysis modules → this module → sqlalchemy only.
This module imports NO analysis module.
"""

from __future__ import annotations

from dataclasses import fields
from typing import TypeVar

from sqlalchemy import text as sql_text
from sqlalchemy.engine import Engine

__all__ = ["load_rows"]

T = TypeVar("T")


def load_rows(
    engine: Engine,
    sql: str,
    *,
    order_by: str,
    row_type: type[T] | None = None,
) -> list[T] | list[dict[str, object]]:
    """Run a clause-free SELECT and return its rows in a fixed order.

    The statement becomes ``{sql} ORDER BY {order_by}`` — callers pass
    a SELECT with no ORDER BY suffix and no trailing semicolon (the
    helper appends the clause; duplicating one or breaking the other is
    a loud SQL error).

    Plain dicts by default. With ``row_type`` (a frozen dataclass),
    every row constructs one from its columns: every field must be
    present (a missing column raises, naming the field); extra columns
    are ignored (the ``SELECT *`` sites).
    """
    statement = sql_text(f"{sql} ORDER BY {order_by}")
    with engine.connect() as conn:
        rows: list[dict[str, object]] = [
            dict(r) for r in conn.execute(statement).mappings()
        ]
    if row_type is None:
        return rows
    names = [f.name for f in fields(row_type)]  # type: ignore[arg-type]
    out: list[T] = []
    for row in rows:
        missing = [n for n in names if n not in row]
        if missing:
            raise ValueError(
                f"{row_type.__name__}: columns missing from the SELECT:"
                f" {', '.join(missing)}"
            )
        out.append(row_type(**{n: row[n] for n in names}))
    return out
