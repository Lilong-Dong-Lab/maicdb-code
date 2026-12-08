# Site data layer module

site/build.py was the last un-refactored monolith: 789 lines carrying
the site's data layer (ORM census, per-channel cards, verbatim
parameter exports, analysis payloads, search index), the render loop,
the curated Chinese overlay mappers, and the CLI in one file. After
architecture-review candidates 1 to 5 landed their seams, nothing
named where the site's query-and-aggregation half ended and the render
half began. Decided 2026-12-08 (architecture-review candidate 6;
design grilling of 2026-12-08, three rounds).

## Considered Options

- **One seam module (chosen)**: `src/maicdb/site_data.py` exposes one
  public entry point, `build_data_layer(engine, data_dir) ->
  list[Path]`. Engine in, written paths out in write order; the caller
  owns `open_readonly`, so the read-only contract stays visible at the
  call site. `slugify` and `_dump` become private helpers in the
  module. site/build.py keeps the CLI, the render loop and the locale
  overlay; `build()` thins to open, build the data layer, render,
  return the combined path list. Import direction: site/build.py →
  maicdb.site_data → maicdb.query / maicdb.analysis.site_payloads /
  maicdb.models, never the reverse. Behavior preservation is proven,
  not asserted: `scripts/ab-site-output.sh` byte-compares `site/_data`
  and `site/_site` between two refs on the frozen artifact, and the 61
  subprocess-driven site tests stay untouched (no direct unit tests,
  so no pin moves; suite counts unchanged).
- **Search-index-only extraction**: rejected. It shaves one output off
  build.py and leaves the monolith standing.
- **Extend maicdb.query**: rejected. The site tier aggregates library
  surfaces (cards, exports, analysis payloads) with its own census and
  index building. That is a different contract from the query
  library's per-question functions, and folding it in would blur both.
- **Per-artifact functions**: rejected. One public function per JSON
  output is the widest surface this could ship, for no second
  consumer.
- **Compute/write split**: rejected. A function returning payloads
  plus a second writing them is a second public name for no current
  consumer. If a consumer ever needs payloads without files, the split
  is a mechanical follow-up.

## Consequences

- Future site data changes go through `maicdb.site_data`. Render,
  locale and CLI changes stay in site/build.py.
- `scripts/ab-site-output.sh` is the site's standing
  behavior-preservation guard, the role `ab-public-surface.sh` plays
  for the analysis surface. Structure PRs run it and cite the output.
- `loading.load_rows` is NOT adopted here: this layer's reads are ORM
  selects and library calls, and no raw-SQL row loads exist in it (the
  only `engine.connect()` in the layer is the ORM census block). The
  candidate-5 rule "analysis modules load through loading.py" is
  analysis-scoped, not site-wide.
- Vocabulary (site data layer, render layer) lives in
  `site_data.py`'s module docstring, the candidate-4/5 pattern.
  GLOSSARY.md stays deleted (PR #113).
