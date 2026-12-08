#!/bin/bash
# A/B byte-stability guard for the site output trees (ADR-0010): run
# site/build.py on two refs against the SAME frozen artifact
# (db/maicdb.sqlite) and byte-compare site/_data and site/_site through
# a (path, sha256) manifest sorted by path. One cmp proves both the
# file set and every file. The site's behavior pin for structure
# changes, mirroring ab-public-surface.sh for the analysis surface.
#
# Runs each ref in a detached worktree: site/build.py resolves its
# render inputs from __file__ (site/templates, site/assets,
# strings.*.json, zh-content.json) and repo_root from its parent's
# parent (CITATION.cff, README.md, db/ downloads). Every input is
# tracked, so each worktree renders from its own sources.
#
# Usage: scripts/ab-site-output.sh <base-ref> [head-ref=HEAD]
# Exit: 0 = byte-identical, 1 = drift (or usage/setup error).
set -euo pipefail
cd "$(dirname "$0")/.."

base=${1:?usage: scripts/ab-site-output.sh <base-ref> [head-ref=HEAD]}
head=${2:-HEAD}
artifact=$(pwd)/db/maicdb.sqlite
[ -f "$artifact" ] || { echo "ab-site: frozen artifact db/maicdb.sqlite not found" >&2; exit 1; }

wt_base=/tmp/ab-site-base
wt_head=/tmp/ab-site-head
cleanup() {
    git worktree remove --force "$wt_base" 2>/dev/null || true
    git worktree remove --force "$wt_head" 2>/dev/null || true
}
trap cleanup EXIT

# (path sha256) per generated file, sorted by path. Generated names
# carry no spaces or newlines (slugs, parameter names, fixed JSON
# names), so plain find|sort|xargs is safe — and any future name that
# breaks that assumption makes shasum fail nonzero (FAIL), never a
# silent wrong PASS.
manifest() {
    (cd "$1" && find _data _site -type f -print | LC_ALL=C sort | xargs shasum -a 256)
}

run_side() {
    local ref=$1 wt=$2 out=$3
    # The builders overwrite in place and never delete (mkdir exist_ok):
    # a stale file from a prior run would enter the manifest and mask a
    # deletion drift. do not remove this clear.
    rm -rf "$out"
    git worktree add --detach "$wt" "$ref" >/dev/null 2>&1
    (cd "$wt" && uv sync --quiet >/dev/null 2>&1 \
        && PYTHONPATH=src uv run --no-sync python site/build.py --db "$artifact" --out "$out" >/dev/null) \
        || { echo "ab-site: uv sync or site build failed on ref $ref — on this machine set UV_DEFAULT_INDEX to the mirror (see the uv.lock guard in .githooks/run-suite.sh)" >&2; exit 1; }
}

run_side "$base" "$wt_base" /tmp/ab-site-out-base
run_side "$head" "$wt_head" /tmp/ab-site-out-head

manifest /tmp/ab-site-out-base > /tmp/ab-site-base.txt
manifest /tmp/ab-site-out-head > /tmp/ab-site-head.txt

if cmp -s /tmp/ab-site-base.txt /tmp/ab-site-head.txt; then
    echo "ab-site: PASS — site/_data and site/_site byte-identical between $base and $head"
    echo "  ($(wc -l < /tmp/ab-site-head.txt | tr -d ' ') files hashed per side; artifact: $(basename "$artifact"))"
    exit 0
else
    echo "ab-site: FAIL — site output DRIFTED between $base and $head" >&2
    diff /tmp/ab-site-base.txt /tmp/ab-site-head.txt | head -40 >&2
    echo "  (manifests: /tmp/ab-site-{base,head}.txt; output trees: /tmp/ab-site-out-{base,head})" >&2
    exit 1
fi
