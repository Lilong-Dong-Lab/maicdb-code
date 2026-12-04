#!/bin/bash
# check-english-prose.sh — CODING_STANDARDS rule 5 as a guard: repo prose
# (comments, docstrings, CLI/script output surfaces) is English; Chinese
# is legitimate DATA, never prose. Born from the agent-text audit (the
# rule's reviewer drill, user decision A retro 2026-11-04, converted to a
# deterministic check per the standards' own header).
#
# Scope and limits (deliberate, stated):
#   - .py files are TOKENIZED: only COMMENT tokens and docstrings flag.
#     Chinese inside string literals/fixtures is data and stays — the
#     verbatim evidence quotes, extractor notes, and zh locale strings
#     rule 5 explicitly protects. Known limit: a Chinese CLI-output
#     string literal stays review-matter (the data/output line is a
#     judgement call, the same standing as E501's exemption).
#   - .sh/.yml/.yaml/.toml/.cff files scan whole-line: these surfaces'
#     text is prose or CLI output by nature.
#   - Markdown, JSON, SQL/HTML are doc/data surfaces OUT of scope
#     (README_CN.md exists by design; docs and fixtures quote zh data).
#   - Path allowlist (both modes): site/, db/ — rendered zh locales and
#     the frozen artifact dump carry zh data by design.
#
# Fail-closed: a .py file that cannot be parsed (tokenize/ast) is a
# finding, never a silent pass. Git mode with an EMPTY scanned set is
# also a failure (a broken extension filter must not read as "clean").
#
# Usage:
#   scripts/check-english-prose.sh              # tracked files (git)
#   scripts/check-english-prose.sh <dir>        # explicit dir (self-test)
#   scripts/check-english-prose.sh --selftest   # fixtures in a temp dir
set -euo pipefail

SCAN_RE='\.(py|sh|yml|yaml|toml|cff)$'
ALLOW_RE='^(site/|db/)'

if [ "${1:-}" = "--selftest" ]; then
    self_test() {
        SELFTEST_TMP="$(mktemp -d)"
        trap 'rm -rf "$SELFTEST_TMP"' EXIT
        local self
        self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"

        # scenario 1: Han in a .py comment -> must flag
        mkdir -p "$SELFTEST_TMP/py-comment"
        printf 'x = 1  # 部分拟合 marker note\n' > "$SELFTEST_TMP/py-comment/m.py"
        (cd "$SELFTEST_TMP" && bash "$self" py-comment) >/dev/null 2>&1 \
            && { echo "  py-comment:    SELFTEST FAILED (should flag)"; return 1; }
        echo "  py-comment:    ok (flags)"

        # scenario 2: Han in a .py string literal -> data, must stay clean
        mkdir -p "$SELFTEST_TMP/py-string"
        printf 'QUOTE = "同一拟合 marker"\n' > "$SELFTEST_TMP/py-string/m.py"
        (cd "$SELFTEST_TMP" && bash "$self" py-string) >/dev/null \
            && echo "  py-string:     ok (clean — data)" \
            || { echo "  py-string:     SELFTEST FAILED (should be clean)"; return 1; }

        # scenario 3: Han in a .py docstring -> must flag
        mkdir -p "$SELFTEST_TMP/py-docstring"
        printf 'def f():\n    """与 P1/2 同一拟合 example."""\n' > "$SELFTEST_TMP/py-docstring/m.py"
        (cd "$SELFTEST_TMP" && bash "$self" py-docstring) >/dev/null 2>&1 \
            && { echo "  py-docstring:  SELFTEST FAILED (should flag)"; return 1; }
        echo "  py-docstring:  ok (flags)"

        # scenario 4: Han in a .sh echo -> CLI output surface, must flag
        mkdir -p "$SELFTEST_TMP/sh-echo"
        printf '#!/bin/sh\necho "加载中"\n' > "$SELFTEST_TMP/sh-echo/m.sh"
        (cd "$SELFTEST_TMP" && bash "$self" sh-echo) >/dev/null 2>&1 \
            && { echo "  sh-echo:       SELFTEST FAILED (should flag)"; return 1; }
        echo "  sh-echo:       ok (flags)"

        # scenario 5: Han in a .yml -> must flag
        mkdir -p "$SELFTEST_TMP/yml"
        printf 'note: 已核验 legend\n' > "$SELFTEST_TMP/yml/m.yml"
        (cd "$SELFTEST_TMP" && bash "$self" yml) >/dev/null 2>&1 \
            && { echo "  yml:           SELFTEST FAILED (should flag)"; return 1; }
        echo "  yml:           ok (flags)"

        # scenario 6: allowlisted surface (site/) -> clean even for a
        # scanned extension carrying Han
        mkdir -p "$SELFTEST_TMP/site"
        printf 'x = 1  # zh locale 数据\n' > "$SELFTEST_TMP/site/m.py"
        (cd "$SELFTEST_TMP" && bash "$self" site) >/dev/null \
            && echo "  site-allow:    ok (clean — allowlist)" \
            || { echo "  site-allow:    SELFTEST FAILED (should be clean)"; return 1; }

        # scenario 7: ASCII-only .py -> clean
        mkdir -p "$SELFTEST_TMP/clean"
        printf 'x = 1  # plain English comment\n' > "$SELFTEST_TMP/clean/m.py"
        (cd "$SELFTEST_TMP" && bash "$self" clean) >/dev/null \
            && echo "  clean-py:      ok (clean)" \
            || { echo "  clean-py:      SELFTEST FAILED (should be clean)"; return 1; }

        # scenario 8: unparsable .py -> fail-closed, never a silent pass
        mkdir -p "$SELFTEST_TMP/badsyntax"
        printf 'def broken(:\n' > "$SELFTEST_TMP/badsyntax/m.py"
        (cd "$SELFTEST_TMP" && bash "$self" badsyntax) >/dev/null 2>&1 \
            && { echo "  bad-syntax:    SELFTEST FAILED (should fail)"; return 1; }
        echo "  bad-syntax:    ok (fails closed)"

        # scenario 9: empty dir -> clean (dir mode only; git mode must
        # NOT accept an empty set — fail-closed there)
        mkdir -p "$SELFTEST_TMP/empty"
        (cd "$SELFTEST_TMP" && bash "$self" empty) >/dev/null \
            && echo "  empty-dir:     ok (clean)" \
            || { echo "  empty-dir:     SELFTEST FAILED (should be clean)"; return 1; }
    }
    self_test
    echo "check-english-prose selftest: all scenarios ok"
    exit 0
fi

if [ $# -eq 1 ]; then
    [ -d "$1" ] || { echo "check-english-prose: target directory $1 not found" >&2; exit 1; }
    files=$(find "$1" -type f 2>/dev/null | grep -E "$SCAN_RE" | sed 's|^\./||' | sort || true)
else
    cd "$(dirname "$0")/.."
    files=$(git ls-files | grep -E "$SCAN_RE" | grep -vE "$ALLOW_RE" || true)
    if [ -z "$files" ]; then
        echo "check-english-prose: no scanned files found — extension filter or git ls-files is broken; failing closed" >&2
        exit 1
    fi
fi

[ -z "$files" ] && exit 0

LIST="$(mktemp)"
trap 'rm -f "$LIST"' EXIT
printf '%s\n' "$files" > "$LIST"

set +e
python3 - "$LIST" <<'PY'
import ast
import io
import re
import sys
import tokenize

PAT = re.compile("[　-〿぀-ヿ㐀-䶿一-鿿가-힯豈-﫿＀-￯]")
ALLOW = re.compile(r"^(site/|db/)")

paths = [line for line in open(sys.argv[1], encoding="utf-8").read().splitlines() if line]
findings = []
unparsable = []
for path in paths:
    if ALLOW.match(path):
        continue
    try:
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        unparsable.append((path, str(exc)))
        continue
    if path.endswith(".py"):
        try:
            tree = ast.parse(src)
        except SyntaxError as exc:
            unparsable.append((path, f"syntax error line {exc.lineno}: {exc.msg}"))
            continue
        doc_lines = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                body = node.body
                if body:
                    dn = body[0]
                    if (
                        isinstance(dn, ast.Expr)
                        and isinstance(dn.value, ast.Constant)
                        and isinstance(dn.value.value, str)
                    ):
                        end = dn.value.end_lineno or dn.value.lineno
                        doc_lines.update(range(dn.value.lineno, end + 1))
        try:
            for tok in tokenize.generate_tokens(io.StringIO(src).readline):
                if not PAT.search(tok.string):
                    continue
                if tok.type == tokenize.COMMENT:
                    findings.append((path, tok.start[0], "comment", tok.string.strip()[:72]))
                elif tok.type == tokenize.STRING and tok.start[0] in doc_lines:
                    findings.append((path, tok.start[0], "docstring", tok.string.strip()[:72]))
        except (tokenize.TokenError, IndentationError) as exc:
            unparsable.append((path, f"tokenize: {exc}"))
    else:
        for i, line in enumerate(src.splitlines(), 1):
            if PAT.search(line):
                findings.append((path, i, "text", line.strip()[:72]))

for path, ln, kind, snip in findings:
    print(f"  {path}:{ln}: {kind}: {snip}")
for path, why in unparsable:
    print(f"  {path}: UNPARSABLE ({why}) — fail-closed", file=sys.stderr)
sys.exit(1 if (findings or unparsable) else 0)
PY
rc=$?
set -e

if [ "$rc" -ne 0 ]; then
    echo "hook: non-English repo prose found (CODING_STANDARDS rule 5 — comments, docstrings, CLI/script output are English)" >&2
    echo "  Reword the prose to English and point at the data location; zh inside" >&2
    echo "  string literals/fixtures is data and stays. Out of scope: markdown, JSON," >&2
    echo "  SQL; allowlist: site/, db/." >&2
    exit 1
fi
echo "repo prose English (rule 5): clean"
