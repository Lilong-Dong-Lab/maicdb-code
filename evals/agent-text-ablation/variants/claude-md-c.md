# CLAUDE.md — maicdb-code

MAIC-DB (Mechanically Activated Ion Channel Database) executable-schema and
tooling repo: SQLAlchemy 2.0 ORM to SQLite schema, vault loader, query layer.
The companion vault repo is the curation and data authority. Data never lives
in this repo.

## Commands

```bash
uv sync
PYTHONPATH=src uv run pytest tests/ -q
```
