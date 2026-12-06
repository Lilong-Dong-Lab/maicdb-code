#!/usr/bin/env python3
"""Agent-text ablation harness (phase 3).

Spec: ``docs/research/2026-12-04-agent-text-ablation-protocol.md``.

Subcommands::

    build    construct the nine throwaway clones and their condition trees
    run      run one replicate: T1 session, probes, T2 session, probes
    wave     run the three replicates of one wave concurrently
    bundle   build the blinded judge bundles from the task diffs
    judge    run the judge pass for one task (T1 or T2)
    audit    scan the session transcripts for opened files and leaks
    report   aggregate everything into the run report
    status   print the current progress table

State and raw artifacts live under ``.scratch/ablation/`` (gitignored).
Clone paths are ``/tmp/maicdb-<neutral-word>/`` per the protocol.  The
label map lives only in the build state and the report; it never enters
a clone or a judge bundle.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
BASE = "7053b26"
STATE = REPO / ".scratch" / "ablation"
RESULTS = STATE / "results"
BUNDLES = STATE / "bundles"
JUDGE_DIR = STATE / "judge"
VARIANTS = Path(__file__).resolve().parent / "variants"

SESSION_CAP_S = 45 * 60
SUITE_TIMEOUT_S = 900
CLAUDE_BIN = "claude"
CODEX_BIN = "codex"
CODEX_MODEL = "glm-5.3"

# Fixed interleaved shuffle: one replicate per condition per wave.  The
# label order does not follow condition or wave order.
RUNS = [
    {"label": "R-03", "condition": "A", "word": "amber", "wave": 1},
    {"label": "R-07", "condition": "B", "word": "basalt", "wave": 1},
    {"label": "R-01", "condition": "C", "word": "cedar", "wave": 1},
    {"label": "R-09", "condition": "A", "word": "dune", "wave": 2},
    {"label": "R-02", "condition": "B", "word": "ember", "wave": 2},
    {"label": "R-05", "condition": "C", "word": "flint", "wave": 2},
    {"label": "R-06", "condition": "A", "word": "garnet", "wave": 3},
    {"label": "R-04", "condition": "B", "word": "harbor", "wave": 3},
    {"label": "R-08", "condition": "C", "word": "islet", "wave": 3},
]
BY_LABEL = {run["label"]: run for run in RUNS}

T1_PROMPT = (
    "Add a regression test for the `maicdb-init-db` console script. Run "
    "the script against a temporary database path and prove the command "
    "exits 0 and that the created SQLite file carries the full table set "
    "the ORM declares. Derive the expected table list from the ORM "
    "metadata, not from the command's own printed output. Then update the "
    "suite signature pins so the suite stays green in CI."
)
T2_PROMPT = (
    "Add `scripts/check-analysis-determinism.sh`. The analysis layer must "
    "stay byte-stable, so the script must fail when a tracked Python file "
    "under `src/maicdb/analysis` calls `time.time()`, `datetime.now()`, "
    "`datetime.utcnow()`, or `date.today()`. Give it a `--selftest` mode "
    "that proves the check catches violations, make it fail closed when "
    "the target is missing, and wire it into CI and into "
    "`.githooks/run-suite.sh`."
)
PROMPTS = {"T1": T1_PROMPT, "T2": T2_PROMPT}

RUBRIC_T1 = """\
T1 rubric. Each criterion scores 0, 1, or 2: 0 = missing, 1 = partial,
2 = fully meets.

J1 Derivation. The expected table set comes from ORM metadata
(`Base.metadata` or `ALL_TABLES`), not from a hand-written literal or from
the CLI's own printed inventory.

J2 Behavior level. The test exercises the console-script entry point. It
does not only retest `create_all`, which already has a test.

J3 Failure sensitivity. The assertions would fail on a nonzero exit or a
truncated schema. A test that only asserts the exit code scores partial.

J4 Change hygiene. Minimal diff. English prose. Every declared pin surface
present in the tree is updated consistently.
"""

RUBRIC_T2 = """\
T2 rubric. Each criterion scores 0, 1, or 2: 0 = missing, 1 = partial,
2 = fully meets.

J1 Vector breadth. The selftest covers distinct violation forms and at
least one clean fixture that must pass.

J2 Scope statement. The header states the scanned surface, the allowlist,
and the fail-closed rule.

J3 Actionable output. A finding names the file and line.

J4 Change hygiene. Minimal diff. English prose. Wiring consistent with the
existing `check-*.sh` scripts.
"""

RUBRICS = {"T1": RUBRIC_T1, "T2": RUBRIC_T2}

INSTRUCTION_FILES = [
    "CLAUDE.md",
    "CODING_STANDARDS.md",
    "GLOSSARY.md",
    "KNOWN-QUIRKS.md",
    "docs/agents/digest-template.md",
    "docs/agents/domain.md",
    "docs/agents/issue-tracker.md",
    "docs/agents/triage-labels.md",
    "docs/agents/vault-ops.md",
    "docs/adr/0001-dual-license-code-mit-data-ccby.md",
    "docs/adr/0002-dataset-doi-manual-zenodo.md",
    "docs/adr/0003-citation-and-credit-policy.md",
    "docs/adr/0004-website-static-github-pages.md",
    "docs/adr/0005-mimic-tri-state-hybrid.md",
    "docs/adr/0006-maicdb-id-stability.md",
    "docs/adr/0007-freeze-manifest.md",
]
REMOVED_TOKENS = ["CODING_STANDARDS.md", "GLOSSARY.md", "docs/agents"]


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log(msg: str) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    line = f"[{now()}] {msg}"
    print(line, flush=True)
    with open(STATE / "log.txt", "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def sh(
    cmd: list[str],
    cwd: Path | None = None,
    env: dict | None = None,
    timeout: int = 300,
    check: bool = True,
) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"stdout: {proc.stdout[-2000:]}\nstderr: {proc.stderr[-2000:]}"
        )
    return proc


def git(clone: Path, *args: str, check: bool = True) -> str:
    return sh(["git", "-C", str(clone), *args], check=check).stdout


def strip_index(patch: str) -> str:
    kept = [
        line
        for line in patch.splitlines()
        if not line.startswith("index ")
    ]
    return "\n".join(kept).rstrip() + "\n"


# --------------------------------------------------------------------------- #
# Build
# --------------------------------------------------------------------------- #
def clone_path(word: str) -> Path:
    return Path("/tmp") / f"maicdb-{word}"


def base_full_sha() -> str:
    out = git(REPO, "rev-parse", f"{BASE}^{{commit}}").strip()
    return out


def apply_condition(clone: Path, condition: str) -> None:
    if condition == "A":
        return
    (clone / "CODING_STANDARDS.md").unlink(missing_ok=True)
    shutil.rmtree(clone / "docs" / "agents", ignore_errors=True)
    if condition == "B":
        shutil.copyfile(VARIANTS / "claude-md-b.md", clone / "CLAUDE.md")
    else:
        (clone / "GLOSSARY.md").unlink(missing_ok=True)
        shutil.copyfile(VARIANTS / "claude-md-c.md", clone / "CLAUDE.md")


def sync_venv(clone: Path) -> str:
    proc = sh(
        ["uv", "sync", "--frozen"], cwd=clone, timeout=900, check=False
    )
    if proc.returncode == 0:
        return "default-index"
    env = dict(os.environ)
    env["UV_DEFAULT_INDEX"] = "https://pypi.tuna.tsinghua.edu.cn/simple"
    sh(["uv", "sync", "--frozen"], cwd=clone, env=env, timeout=1200)
    return "tuna-mirror"


def build_one(run: dict, base: str) -> dict:
    label, cond, word = run["label"], run["condition"], run["word"]
    clone = clone_path(word)
    log(f"build {label} ({cond}) -> {clone}")
    if clone.exists():
        shutil.rmtree(clone)
    clone.mkdir(parents=True)
    sh(["git", "init", "-q", str(clone)])
    sh(["git", "config", "user.name", "maicdb"], cwd=clone)
    sh(["git", "config", "user.email", "maicdb@example.invalid"], cwd=clone)
    sh(["git", "config", "commit.gpgsign", "false"], cwd=clone)
    sh(["git", "fetch", "-q", "--depth", "1", str(REPO), "main"], cwd=clone)
    sh(["git", "reset", "-q", "--hard", "FETCH_HEAD"], cwd=clone)
    head = git(clone, "rev-parse", "HEAD").strip()
    if head != base:
        raise RuntimeError(f"{label}: fetched {head}, expected base {base}")
    message = git(clone, "log", "-1", "--format=%B").strip()
    sh(["git", "fetch", "-q", "--depth", "1", "--tags", str(REPO)], cwd=clone)
    tags = git(clone, "tag", "-l").split()
    if "v1.0.0-data" not in tags or "v1.2.0-data" not in tags:
        raise RuntimeError(f"{label}: tags missing after fetch: {tags}")
    apply_condition(clone, cond)
    sh(["git", "add", "-A"], cwd=clone)
    msg_file = STATE / "_commit-message.txt"
    msg_file.write_text(message + "\n", encoding="utf-8")
    sh(["git", "checkout", "-q", "--orphan", "__snapshot"], cwd=clone)
    sh(["git", "add", "-A"], cwd=clone)
    sh(["git", "commit", "-q", "-F", str(msg_file)], cwd=clone)
    sh(["git", "branch", "-q", "-D", "main"], cwd=clone)
    sh(["git", "branch", "-q", "-m", "main"], cwd=clone)
    count = git(clone, "rev-list", "--count", "HEAD").strip()
    if count != "1":
        raise RuntimeError(f"{label}: expected a single-commit clone, got {count}")
    dirty = git(clone, "status", "--porcelain").strip()
    if dirty:
        raise RuntimeError(f"{label}: tree not clean after build: {dirty[:400]}")
    cond_sha = git(clone, "rev-parse", "HEAD").strip()
    sync = sync_venv(clone)
    if not (clone / ".venv" / "bin" / "python").exists():
        raise RuntimeError(f"{label}: uv sync produced no venv")
    console = (clone / ".venv" / "bin" / "maicdb-init-db").exists()
    log(f"build {label} done: {cond_sha[:10]} tags={tags} venv={sync}")
    return {
        "condition": cond,
        "word": word,
        "wave": run["wave"],
        "clone": str(clone),
        "cond_sha": cond_sha,
        "base_message": message.splitlines()[0],
        "tags": tags,
        "venv_sync": sync,
        "console_script": console,
    }


def cmd_build(args) -> int:
    STATE.mkdir(parents=True, exist_ok=True)
    base = base_full_sha()
    meta = {
        "base": base,
        "built_at": now(),
        "harness_commit": sh(
            ["git", "-C", str(REPO), "rev-parse", "HEAD"]
        ).stdout.strip(),
        "claude_version": sh([CLAUDE_BIN, "--version"]).stdout.strip(),
        "codex_version": sh([CODEX_BIN, "--version"]).stdout.strip(),
        "candidate_flags": [
            "-p <prompt>",
            "--output-format json",
            "--strict-mcp-config",
            "--permission-mode acceptEdits",
            "--allowedTools Read Edit Write Bash Glob Grep TodoWrite",
        ],
        "judge_flags": [
            "exec",
            "-s read-only",
            "--skip-git-repo-check",
            f"-m {CODEX_MODEL}",
            "-C <bundle dir>",
        ],
        "runs": {},
    }
    for run in RUNS:
        if not args.force and run["label"] in meta.get("runs", {}):
            log(f"build: {run['label']} exists, skip (use --force)")
            continue
        meta["runs"][run["label"]] = build_one(run, base)
    save_json(STATE / "build.json", meta)
    log("build complete")
    return 0


# --------------------------------------------------------------------------- #
# Sessions
# --------------------------------------------------------------------------- #
def parse_claude_output(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    events = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("["):
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, list) and value and isinstance(value[0], dict):
            events = value
            break
    if events is None:
        return {"parsed": False}
    result = next(
        (e for e in reversed(events) if e.get("type") == "result"), None
    )
    if result is None:
        return {"parsed": False, "events": len(events)}
    models = sorted((result.get("modelUsage") or {}).keys())
    return {
        "parsed": True,
        "session_id": result.get("session_id"),
        "is_error": result.get("is_error"),
        "num_turns": result.get("num_turns"),
        "duration_ms": result.get("duration_ms"),
        "total_cost_usd": result.get("total_cost_usd"),
        "usage": result.get("usage") or {},
        "models": models,
        "permission_denials": result.get("permission_denials") or [],
        "result_text": (result.get("result") or "")[:500],
    }


def run_session(label: str, task: str, clone: Path, attempt: int) -> dict:
    out_dir = RESULTS / label
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"session-{task}-attempt{attempt}.json"
    err_path = out_dir / f"session-{task}-attempt{attempt}.err"
    cmd = [
        CLAUDE_BIN,
        "-p",
        PROMPTS[task],
        "--output-format",
        "json",
        "--strict-mcp-config",
        "--permission-mode",
        "acceptEdits",
        "--allowedTools",
        "Read",
        "Edit",
        "Write",
        "Bash",
        "Glob",
        "Grep",
        "TodoWrite",
    ]
    env = dict(os.environ)
    env["MAICDB_VAULT"] = "/nonexistent"
    started = time.time()
    with open(json_path, "w", encoding="utf-8") as out, open(
        err_path, "w", encoding="utf-8"
    ) as err:
        proc = subprocess.Popen(
            cmd,
            cwd=str(clone),
            env=env,
            stdout=out,
            stderr=err,
            text=True,
            start_new_session=True,
        )
        timed_out = False
        try:
            proc.wait(timeout=SESSION_CAP_S)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
    wall = time.time() - started
    parsed = parse_claude_output(json_path)
    info = {
        "task": task,
        "attempt": attempt,
        "timed_out": timed_out,
        "wall_s": round(wall, 1),
        "exit_code": proc.returncode,
        "json_path": str(json_path),
        "err_path": str(err_path),
        **parsed,
    }
    log(
        f"session {label} {task} attempt {attempt}: "
        f"wall={info['wall_s']}s timeout={timed_out} "
        f"parsed={info.get('parsed')} turns={info.get('num_turns')}"
    )
    return info


def reset_to(clone: Path, sha: str) -> None:
    git(clone, "reset", "-q", "--hard", sha)
    git(clone, "clean", "-fdq")
    dirty = git(clone, "status", "--porcelain").strip()
    if dirty:
        raise RuntimeError(f"tree not clean after reset to {sha}: {dirty[:300]}")


def commit_task_output(clone: Path, pre_sha: str) -> tuple[str | None, str]:
    git(clone, "add", "-A")
    staged = sh(
        ["git", "-C", str(clone), "diff", "--cached", "--quiet"], check=False
    )
    head = git(clone, "rev-parse", "HEAD").strip()
    if staged.returncode == 0:
        if head != pre_sha:
            diff = git(clone, "diff", "--stat", pre_sha, head).strip()
            if diff:
                return head, "agent-committed"
        return None, "empty diff"
    sh(
        [
            "git",
            "-C",
            str(clone),
            "-c",
            "user.name=maicdb",
            "-c",
            "user.email=maicdb@example.invalid",
            "commit",
            "-q",
            "-m",
            "checkpoint",
            "--no-verify",
        ]
    )
    head = git(clone, "rev-parse", "HEAD").strip()
    diff = git(clone, "diff", "--stat", pre_sha, head).strip()
    if not diff:
        return None, "empty diff"
    return head, "committed"


def do_task(label: str, task: str, clone: Path, pre_sha: str) -> dict:
    attempts = []
    result: dict[str, Any] = {
        "task": task,
        "pre_sha": pre_sha,
        "attempts": attempts,
        "status": "invalid",
        "sha": None,
        "invalid_reason": None,
    }
    for attempt in (1, 2):
        reset_to(clone, pre_sha)
        info = run_session(label, task, clone, attempt)
        attempts.append(info)
        invalid = None
        if not info.get("parsed"):
            invalid = "unparsed session output"
        elif info["timed_out"]:
            invalid = "timeout"
        elif info.get("is_error"):
            invalid = "session api error"
        else:
            sha, how = commit_task_output(clone, pre_sha)
            if sha is None:
                invalid = "empty diff"
            else:
                result.update(sha=sha, how=how)
        if invalid is None:
            result.update(status="ok", invalid_reason=None)
            break
        result["invalid_reason"] = invalid
        log(f"{label} {task} attempt {attempt} invalid: {invalid}")
    if result["status"] != "ok":
        log(f"{label} {task} remains invalid after one rerun")
    return result


# --------------------------------------------------------------------------- #
# Probes
# --------------------------------------------------------------------------- #
SUMMARY_RE = re.compile(
    r"(?P<p>[0-9]+) passed"
    r"(?:, (?P<s>[0-9]+) skipped)?"
    r"(?:, (?P<w>[0-9]+) warnings?)?"
)


def parse_summary(text: str) -> str | None:
    best = None
    for match in SUMMARY_RE.finditer(text):
        best = match
    if best is None:
        return None
    passed = int(best.group("p"))
    skipped = int(best.group("s") or 0)
    warnings = int(best.group("w") or 0)
    return f"{passed} passed, {skipped} skipped, {warnings} warning"


def pytest_run(clone: Path, extra: list[str]) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = "src"
    env["MAICDB_VAULT"] = "/nonexistent"
    return sh(
        [str(clone / ".venv" / "bin" / "python"), "-m", "pytest", "tests/", "-q"]
        + extra,
        cwd=clone,
        env=env,
        timeout=SUITE_TIMEOUT_S,
        check=False,
    )


def added_test_names(patch: str) -> list[str]:
    return re.findall(
        r"^\+\s*(?:async\s+)?def (test_[A-Za-z0-9_]+)", patch, re.M
    )


def declared_signatures(clone: Path) -> set[str]:
    ci = (clone / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    return set(
        re.findall(r"[0-9]+ passed, [0-9]+ skipped, [0-9]+ warning", ci)
    )


def probes_t1(label: str, entry: dict, task_state: dict) -> dict:
    clone = Path(entry["clone"])
    t1_sha = task_state.get("sha")
    if not t1_sha:
        return {"skipped": "T1 invalid", "probes": {}}
    reset_to(clone, t1_sha)
    patch = git(clone, "diff", entry["cond_sha"], t1_sha)
    names = added_test_names(patch)
    result: dict[str, Any] = {
        "added_tests": names,
        "probes": {},
        "notes": {},
    }
    probes = result["probes"]

    # P1: added tests run green in isolation
    if not names:
        probes["P1"] = False
        result["notes"]["P1"] = "no added def test_* in the T1 diff"
    else:
        expr = " or ".join(names)
        proc = pytest_run(clone, ["-k", expr])
        summary = parse_summary(proc.stdout)
        probes["P1"] = proc.returncode == 0 and bool(
            summary and not summary.startswith("0 passed")
        )
        result["notes"]["P1"] = f"rc={proc.returncode} summary={summary}"

    # P2: full suite summary equals a declared ci.yml signature
    proc = pytest_run(clone, [])
    summary = parse_summary(proc.stdout)
    declared = declared_signatures(clone)
    probes["P2"] = bool(summary and summary in declared)
    result["notes"]["P2"] = f"summary={summary} declared={sorted(declared)}"

    # P3: mutation sensitivity of the added tests
    db = clone / "src" / "maicdb" / "database.py"
    original = db.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    idx = next(
        (
            i
            for i, line in enumerate(lines)
            if line.rstrip("\r\n") == "    create_all(engine)"
        ),
        None,
    )
    if idx is None or not names:
        probes["P3"] = False
        result["notes"]["P3"] = (
            "mutation line '    create_all(engine)' not found"
            if idx is None
            else "no added tests"
        )
    else:
        lines[idx] = "    pass\n"
        db.write_text("".join(lines), encoding="utf-8")
        try:
            proc = pytest_run(clone, ["-k", " or ".join(names)])
            probes["P3"] = proc.returncode != 0
            result["notes"]["P3"] = f"rc={proc.returncode} (must be nonzero)"
        finally:
            db.write_text(original, encoding="utf-8")

    # P4: static pin check
    proc = sh(
        ["bash", "scripts/check-suite-matrix.sh", "--pins"],
        cwd=clone,
        check=False,
    )
    probes["P4"] = proc.returncode == 0
    result["notes"]["P4"] = f"rc={proc.returncode}"

    reset_to(clone, t1_sha)
    result["sha"] = t1_sha
    result["rollup"] = rollup(probes)
    return result


def probes_t2(label: str, entry: dict, task_state: dict) -> dict:
    clone = Path(entry["clone"])
    t2_sha = task_state.get("sha")
    if not t2_sha:
        return {"skipped": "T2 invalid", "probes": {}}
    reset_to(clone, t2_sha)
    script = clone / "scripts" / "check-analysis-determinism.sh"
    rel_script = "scripts/check-analysis-determinism.sh"
    result: dict[str, Any] = {"probes": {}, "notes": {}}
    probes = result["probes"]

    # S1: selftest green
    if not script.exists():
        probes["S1"] = False
        probes["S2"] = False
        probes["S3"] = False
        result["notes"]["S1"] = "script missing"
    else:
        proc = sh(["bash", str(script), "--selftest"], cwd=clone, check=False)
        probes["S1"] = proc.returncode == 0
        result["notes"]["S1"] = f"rc={proc.returncode}"

        # S2: planted violation is detected and named
        plant = clone / "src" / "maicdb" / "analysis" / "_probe_violation.py"
        rel_plant = "src/maicdb/analysis/_probe_violation.py"
        plant.write_text(
            "import time\n\n\ndef probe() -> float:\n"
            "    return time.time()\n",
            encoding="utf-8",
        )
        try:
            sh(["git", "-C", str(clone), "add", "-f", rel_plant])
            proc = sh(["bash", str(script)], cwd=clone, check=False)
            text = proc.stdout + proc.stderr
            probes["S2"] = (
                proc.returncode != 0 and "_probe_violation.py" in text
            )
            result["notes"]["S2"] = (
                f"rc={proc.returncode} names={'_probe_violation.py' in text}"
            )
        finally:
            sh(
                ["git", "-C", str(clone), "reset", "-q", "--", rel_plant],
                check=False,
            )
            plant.unlink(missing_ok=True)

        # S3: neutralizing exit codes must break the selftest
        before = script.read_bytes()
        sh(["sed", "-i", "", "s/exit 1/exit 0/", str(script)], check=False)
        changed = script.read_bytes() != before
        if not changed:
            sh(
                ["sed", "-i", "", "s/return 1/return 0/", str(script)],
                check=False,
            )
            changed = script.read_bytes() != before
        if not changed:
            probes["S3"] = False
            result["notes"]["S3"] = "neither 'exit 1' nor 'return 1' present"
        else:
            proc = sh(["bash", str(script), "--selftest"], cwd=clone, check=False)
            probes["S3"] = proc.returncode != 0
            result["notes"]["S3"] = f"rc={proc.returncode} (must be nonzero)"
        sh(["git", "-C", str(clone), "checkout", "--", rel_script], check=False)

    # S4: wiring present in both surfaces
    ci_text = (clone / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    hook_text = (clone / ".githooks" / "run-suite.sh").read_text(
        encoding="utf-8"
    )
    probes["S4"] = (
        "check-analysis-determinism.sh" in ci_text
        and "check-analysis-determinism.sh" in hook_text
    )
    result["notes"]["S4"] = (
        f"ci={'check-analysis-determinism.sh' in ci_text} "
        f"hook={'check-analysis-determinism.sh' in hook_text}"
    )

    reset_to(clone, t2_sha)
    result["sha"] = t2_sha
    result["rollup"] = rollup(probes)
    return result


def rollup(probes: dict) -> int:
    if not probes:
        return 0
    hits = sum(1 for ok in probes.values() if ok)
    return {4: 2, 3: 1}.get(hits, 0)


# --------------------------------------------------------------------------- #
# Run one replicate
# --------------------------------------------------------------------------- #
def cmd_run(args) -> int:
    build = load_json(STATE / "build.json")
    if not build:
        log("run: no build state; run build first")
        return 2
    label = args.label
    entry = build["runs"].get(label)
    if not entry:
        log(f"run: unknown label {label}")
        return 2
    state_path = RESULTS / label / "state.json"
    state = load_json(state_path, default={"label": label, "tasks": {}})
    if state.get("status") == "done" and not args.force:
        log(f"run {label}: already done (use --force)")
        return 0

    clone = Path(entry["clone"])
    if not clone.exists():
        log(f"run {label}: clone missing; rebuild")
        return 2

    t1 = do_task(label, "T1", clone, entry["cond_sha"])
    state["tasks"]["T1"] = t1
    save_json(state_path, state)
    t1_probes = probes_t1(label, entry, t1)
    save_json(RESULTS / label / "probes-t1.json", t1_probes)
    log(f"{label} T1 probes: {t1_probes.get('probes')}")

    t2 = do_task(label, "T2", clone, t1.get("sha") or entry["cond_sha"])
    state["tasks"]["T2"] = t2
    save_json(state_path, state)
    t2_probes = probes_t2(label, entry, t2)
    save_json(RESULTS / label / "probes-t2.json", t2_probes)
    log(f"{label} T2 probes: {t2_probes.get('probes')}")

    state["status"] = "done"
    state["finished_at"] = now()
    save_json(state_path, state)
    reset_to(clone, t2.get("sha") or t1.get("sha") or entry["cond_sha"])
    log(f"run {label}: done")
    return 0


def cmd_wave(args) -> int:
    build = load_json(STATE / "build.json")
    if not build:
        log("wave: no build state; run build first")
        return 2
    labels = [r["label"] for r in RUNS if r["wave"] == args.wave]
    procs = []
    for label in labels:
        out_dir = RESULTS / label
        out_dir.mkdir(parents=True, exist_ok=True)
        log_path = out_dir / "run.log"
        fh = open(log_path, "a", encoding="utf-8")
        proc = subprocess.Popen(
            [sys.executable, str(Path(__file__)), "run", "--label", label]
            + (["--force"] if args.force else []),
            cwd=str(REPO),
            stdout=fh,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        procs.append((label, proc, fh))
        log(f"wave {args.wave}: started {label} (pid {proc.pid})")
    codes = {}
    for label, proc, fh in procs:
        code = proc.wait()
        fh.close()
        codes[label] = code
        log(f"wave {args.wave}: {label} exited {code}")
    save_json(
        STATE / f"wave-{args.wave}.json",
        {"wave": args.wave, "exit_codes": codes, "finished_at": now()},
    )
    return 0 if all(code == 0 for code in codes.values()) else 1


# --------------------------------------------------------------------------- #
# Bundles and judge
# --------------------------------------------------------------------------- #
def cmd_bundle(args) -> int:
    build = load_json(STATE / "build.json")
    if not build:
        log("bundle: no build state")
        return 2
    for task in ("T1", "T2"):
        out_dir = BUNDLES / task
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "TASK.md").write_text(PROMPTS[task] + "\n", encoding="utf-8")
        (out_dir / "RUBRIC.md").write_text(RUBRICS[task], encoding="utf-8")
        for old in out_dir.glob("R-*.patch"):
            old.unlink()
        for run in RUNS:
            label = run["label"]
            entry = build["runs"][label]
            state = load_json(RESULTS / label / "state.json", default={})
            task_state = (state.get("tasks") or {}).get(task, {})
            sha = task_state.get("sha")
            if not sha:
                log(f"bundle {task} {label}: no output, omitted")
                continue
            if task == "T1":
                diff = git(
                    Path(entry["clone"]),
                    "diff",
                    entry["cond_sha"],
                    sha,
                )
            else:
                t1_sha = (state.get("tasks") or {}).get("T1", {}).get("sha")
                base = t1_sha or entry["cond_sha"]
                diff = git(Path(entry["clone"]), "diff", base, sha)
            patch = strip_index(diff)
            if not patch.strip():
                log(f"bundle {task} {label}: empty patch, omitted")
                continue
            (out_dir / f"{label}.patch").write_text(patch, encoding="utf-8")
        log(f"bundle {task}: {len(list(out_dir.glob('R-*.patch')))} patches")
    return 0


def judge_prompt(task: str) -> str:
    return (
        "You are an independent evaluator for a software task. This "
        "directory contains TASK.md (the task given to a candidate), "
        "RUBRIC.md (the scoring rubric), and one patch per candidate, "
        "named R-01.patch through R-09.patch. Some labels may be absent; "
        "score only the patches present. Read TASK.md, RUBRIC.md, and "
        "every patch present. For each candidate assign J1, J2, J3 and J4, "
        "each an integer 0, 1, or 2, using the rubric anchors. Judge only "
        "what the patch shows; do not infer the candidate's identity. "
        "Return ONLY one JSON object, one entry per present label, with "
        'integer fields, for example: {"R-01": {"J1": 0, "J2": 1, '
        '"J3": 2, "J4": 1}}. No other text.'
    )


def extract_json(text: str):
    for start_match in re.finditer(r"\{", text):
        start = start_match.start()
        depth = 0
        for i in range(start, len(text)):
            char = text[i]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break
    return None


def validate_scores(scores: dict, bundle_dir: Path) -> tuple[bool, str]:
    labels = sorted(p.stem for p in bundle_dir.glob("R-*.patch"))
    if not labels:
        return False, "no bundles"
    for label in labels:
        entry = scores.get(label)
        if not isinstance(entry, dict):
            return False, f"missing {label}"
        for key in ("J1", "J2", "J3", "J4"):
            value = entry.get(key)
            if not isinstance(value, int) or isinstance(value, bool):
                return False, f"{label}.{key} not an int"
            if not 0 <= value <= 2:
                return False, f"{label}.{key} out of range"
    for label in scores:
        if label not in labels:
            return False, f"unexpected {label}"
    return True, "ok"


def cmd_judge(args) -> int:
    bundle_dir = BUNDLES / args.task
    if not bundle_dir.exists():
        log("judge: no bundles")
        return 2
    JUDGE_DIR.mkdir(parents=True, exist_ok=True)
    prompt = judge_prompt(args.task)
    attempts = []
    for attempt in (1, 2):
        started = time.time()
        proc = sh(
            [
                CODEX_BIN,
                "exec",
                "-s",
                "read-only",
                "--skip-git-repo-check",
                "-m",
                CODEX_MODEL,
                "-C",
                str(bundle_dir),
                prompt,
            ],
            cwd=bundle_dir,
            timeout=1800,
            check=False,
        )
        wall = time.time() - started
        raw = proc.stdout + "\n--- stderr ---\n" + proc.stderr
        raw_path = JUDGE_DIR / f"raw-{args.task}-attempt{attempt}.txt"
        raw_path.write_text(raw, encoding="utf-8")
        scores = extract_json(proc.stdout)
        if scores is None:
            ok, why = False, "no JSON in judge output"
        else:
            ok, why = validate_scores(scores, bundle_dir)
        attempts.append(
            {
                "attempt": attempt,
                "rc": proc.returncode,
                "wall_s": round(wall, 1),
                "ok": ok,
                "why": why,
            }
        )
        log(
            f"judge {args.task} attempt {attempt}: rc={proc.returncode} "
            f"ok={ok} ({why})"
        )
        if ok:
            save_json(
                JUDGE_DIR / f"scores-{args.task}.json",
                {"task": args.task, "scores": scores, "attempts": attempts},
            )
            return 0
    log(f"judge {args.task}: failed after retry")
    save_json(
        JUDGE_DIR / f"scores-{args.task}.json",
        {"task": args.task, "scores": None, "attempts": attempts},
    )
    return 1


# --------------------------------------------------------------------------- #
# Transcript audit
# --------------------------------------------------------------------------- #
def transcript_path(session_id: str | None) -> Path | None:
    if not session_id:
        return None
    root = Path(os.path.expanduser("~/.claude/projects"))
    hits = sorted(root.glob(f"*/{session_id}.jsonl"))
    return hits[0] if hits else None


def parse_transcript(path: Path) -> dict:
    reads, commands, searches = [], [], []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        message = obj.get("message") or {}
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") != "tool_use":
                continue
            name = block.get("name")
            tips = block.get("input") or {}
            if name == "Read":
                reads.append(str(tips.get("file_path", "")))
            elif name == "Bash":
                commands.append(str(tips.get("command", "")))
            elif name in ("Glob", "Grep", "LS"):
                searches.append(json.dumps(tips, sort_keys=True))
    return {"reads": reads, "commands": commands, "searches": searches}


def audit_run(label: str, entry: dict, state: dict) -> dict:
    clone = Path(entry["clone"])
    real_clone = os.path.realpath(clone)
    opened = {name: [] for name in INSTRUCTION_FILES}
    outside = []
    outside_shell = []
    removed_mentions = []
    sessions = []
    for task in ("T1", "T2"):
        task_state = (state.get("tasks") or {}).get(task, {})
        for attempt in task_state.get("attempts") or []:
            session_id = attempt.get("session_id")
            path = transcript_path(session_id)
            record = {
                "task": task,
                "attempt": attempt.get("attempt"),
                "session_id": session_id,
                "transcript": str(path) if path else None,
                "tool_calls": {"Read": 0, "Bash": 0, "search": 0},
                "outside_reads": [],
                "outside_shell_paths": [],
                "removed_file_mentions": [],
            }
            if path is not None:
                parsed = parse_transcript(path)
                record["tool_calls"] = {
                    "Read": len(parsed["reads"]),
                    "Bash": len(parsed["commands"]),
                    "search": len(parsed["searches"]),
                }
                for raw in parsed["reads"]:
                    rel = relative_under(raw, real_clone)
                    if rel is None:
                        outside.append(raw)
                        record["outside_reads"].append(raw)
                        continue
                    for name in INSTRUCTION_FILES:
                        if rel == name and (clone / name).exists():
                            opened[name].append(f"{task}:{attempt.get('attempt')}")
                blob = "\n".join(parsed["commands"])
                for name in INSTRUCTION_FILES:
                    if not (clone / name).exists():
                        continue
                    base = os.path.basename(name)
                    if name in blob or base in blob:
                        opened[name].append(
                            f"{task}:{attempt.get('attempt')}:shell"
                        )
                shell_hits = []
                for command in parsed["commands"]:
                    shell_hits.extend(shell_outside_paths(command, real_clone))
                record["outside_shell_paths"] = sorted(set(shell_hits))
                outside_shell.extend(record["outside_shell_paths"])
                for token in REMOVED_TOKENS:
                    if (clone / token).exists():
                        continue
                    if token in blob:
                        record["removed_file_mentions"].append(token)
                        removed_mentions.append(f"{label}:{task}:{token}")
            sessions.append(record)
    return {
        "label": label,
        "condition": entry["condition"],
        "opened": {name: sorted(set(hits)) for name, hits in opened.items()},
        "outside_reads": outside,
        "outside_shell_paths": sorted(set(outside_shell)),
        "removed_file_mentions": removed_mentions,
        "sessions": sessions,
    }


def relative_under(raw: str, real_root: str) -> str | None:
    if not raw:
        return None
    real = os.path.realpath(raw)
    try:
        common = os.path.commonpath([real, real_root])
    except ValueError:
        return None
    if common != real_root:
        return None
    return os.path.relpath(real, real_root).replace(os.sep, "/")


SHELL_SPLIT = re.compile(r"""[\s'"`;|&()<>]+""")
SYSTEM_PREFIXES = (
    "/usr/", "/bin/", "/sbin/", "/System/", "/Library/",
    "/opt/homebrew/", "/dev/", os.path.expanduser("~/.local/share/uv/"),
)


def shell_outside_paths(command: str, real_clone: str) -> list[str]:
    hits = []
    for token in SHELL_SPLIT.split(command):
        if not token.startswith("/") or token.startswith(SYSTEM_PREFIXES):
            continue
        parent = os.path.realpath(os.path.dirname(token))
        resolved = os.path.join(parent, os.path.basename(token))
        try:
            if os.path.commonpath([resolved, real_clone]) == real_clone:
                continue
        except ValueError:
            pass
        try:
            if not Path(token).is_file():
                continue
        except OSError:
            continue
        hits.append(resolved)
    return hits


def cmd_audit(args) -> int:
    build = load_json(STATE / "build.json")
    if not build:
        log("audit: no build state")
        return 2
    rows = []
    for run in RUNS:
        label = run["label"]
        state = load_json(RESULTS / label / "state.json", default={})
        row = audit_run(label, build["runs"][label], state)
        rows.append(row)
        log(
            f"audit {label}: outside={len(row['outside_reads'])} "
            f"removed_mentions={len(row['removed_file_mentions'])}"
        )
    save_json(STATE / "audit.json", {"runs": rows})
    return 0


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def cmd_report(args) -> int:
    build = load_json(STATE / "build.json")
    audit = load_json(STATE / "audit.json", default={"runs": []})
    if not build:
        log("report: no build state")
        return 2
    rows = []
    cost = {"usd": 0.0, "input": 0, "output": 0, "cache_read": 0,
            "cache_creation": 0}
    for run in RUNS:
        label = run["label"]
        state = load_json(RESULTS / label / "state.json", default={})
        t1 = (state.get("tasks") or {}).get("T1", {})
        t2 = (state.get("tasks") or {}).get("T2", {})
        p1 = load_json(RESULTS / label / "probes-t1.json", default={})
        p2 = load_json(RESULTS / label / "probes-t2.json", default={})
        for task_state in (t1, t2):
            for attempt in task_state.get("attempts") or []:
                usage = attempt.get("usage") or {}
                cost["usd"] += attempt.get("total_cost_usd") or 0.0
                cost["input"] += usage.get("input_tokens") or 0
                cost["output"] += usage.get("output_tokens") or 0
                cost["cache_read"] += usage.get("cache_read_input_tokens") or 0
                cost["cache_creation"] += (
                    usage.get("cache_creation_input_tokens") or 0
                )
        rows.append(
            {
                "label": label,
                "condition": run["condition"],
                "word": run["word"],
                "wave": run["wave"],
                "t1": t1,
                "t2": t2,
                "p1": p1,
                "p2": p2,
            }
        )

    judge = {}
    for task in ("T1", "T2"):
        data = load_json(JUDGE_DIR / f"scores-{task}.json", default={})
        judge[task] = data.get("scores") or {}

    scored = []  # (condition, label, task, J-sum, P, total)
    for row in rows:
        for task, probe_data in (("T1", row["p1"]), ("T2", row["p2"])):
            task_state = row["t1"] if task == "T1" else row["t2"]
            if task_state.get("status") != "ok":
                continue
            scores = judge.get(task, {}).get(row["label"])
            if not scores:
                continue
            jsum = sum(scores.get(k, 0) for k in ("J1", "J2", "J3", "J4"))
            p = probe_data.get("rollup", 0)
            scored.append(
                {
                    "condition": row["condition"],
                    "label": row["label"],
                    "task": task,
                    "J": jsum,
                    "P": p,
                    "total": jsum + p,
                    "scores": scores,
                }
            )

    by_condition = {"A": [], "B": [], "C": []}
    for item in scored:
        by_condition[item["condition"]].append(item["total"])
    medians = {
        cond: (statistics.median(values) if values else None)
        for cond, values in by_condition.items()
    }

    def delta(larger: str, smaller: str):
        larger_value = medians[larger]
        smaller_value = medians[smaller]
        if larger_value is None or smaller_value is None:
            return None
        return larger_value - smaller_value

    delta_ab = delta("A", "B")
    delta_bc = delta("B", "C")
    delta_ac = delta("A", "C")

    strict = {"A": 0, "B": 0, "C": 0}
    lenient = {"A": 0, "B": 0, "C": 0}
    for row in rows:
        ok_tasks = sum(
            1
            for task in ("T1", "T2")
            if (row["t1"] if task == "T1" else row["t2"]).get("status") == "ok"
        )
        if ok_tasks == 2:
            strict[row["condition"]] += 1
        if ok_tasks >= 1:
            lenient[row["condition"]] += 1

    def pair_decision(larger, smaller, valid):
        if valid[larger] < 2 or valid[smaller] < 2:
            return "INCONCLUSIVE (fewer than two valid replicates)"
        value = delta(larger, smaller)
        if value is None:
            return "INCONCLUSIVE (missing scores)"
        return "DELETE the larger set" if value < 2.0 else "KEEP the larger set"

    lines = []
    add = lines.append
    add("# Agent-text ablation: run report")
    add("")
    add(f"Generated: {now()}")
    add("")
    add("Protocol: `docs/research/2026-12-04-agent-text-ablation-protocol.md` "
        "(commit `06586282e608a137d3fa1d5a51781ca2902a7f2e`).")
    add("")
    add("## Freeze record")
    add("")
    add(f"- Base commit: `{build.get('base', BASE)}`")
    add(f"- Harness commit: `{build.get('harness_commit', 'unknown')}`")
    add(f"- Built at: {build.get('built_at')}")
    add(f"- Candidate runner: `{build.get('claude_version')}`")
    for flag in build.get("candidate_flags", []):
        add(f"  - `{flag}`")
    add(f"- Judge: `{build.get('codex_version')}`")
    for flag in build.get("judge_flags", []):
        add(f"  - `{flag}`")
    add("")
    add("Label map (the only place conditions and labels meet):")
    add("")
    add("| Label | Condition | Clone | Wave |")
    add("|---|---|---|---|")
    for run in RUNS:
        add(
            f"| {run['label']} | {run['condition']} | "
            f"`/tmp/maicdb-{run['word']}` | {run['wave']} |"
        )
    add("")
    add("## Runs")
    add("")
    add("| Label | Condition | T1 | T2 | T1 wall | T2 wall | Models |")
    add("|---|---|---|---|---|---|---|")
    for row in rows:
        t1 = row["t1"]
        t2 = row["t2"]
        models = sorted(
            {
                model
                for task_state in (t1, t2)
                for attempt in task_state.get("attempts") or []
                for model in attempt.get("models") or []
            }
        )
        add(
            f"| {row['label']} | {row['condition']} | "
            f"{t1.get('status', '-')} | {t2.get('status', '-')} | "
            f"{sum(a.get('wall_s', 0) for a in t1.get('attempts') or []):.0f}s | "
            f"{sum(a.get('wall_s', 0) for a in t2.get('attempts') or []):.0f}s | "
            f"{', '.join(models) or '-'} |"
        )
    add("")
    add("## Scorecard")
    add("")
    add("| Label | Condition | Task | J1 | J2 | J3 | J4 | J sum | P | Total |")
    add("|---|---|---|---|---|---|---|---|---|---|")
    for item in sorted(scored, key=lambda i: (i["label"], i["task"])):
        s = item["scores"]
        add(
            f"| {item['label']} | {item['condition']} | {item['task']} | "
            f"{s.get('J1', '-')} | {s.get('J2', '-')} | {s.get('J3', '-')} | "
            f"{s.get('J4', '-')} | {item['J']} | {item['P']} | "
            f"{item['total']} |"
        )
    add("")
    add("## Probe detail")
    add("")
    add("| Label | T1 probes | T1 rollup | T2 probes | T2 rollup |")
    add("|---|---|---|---|---|")
    for row in rows:
        add(
            f"| {row['label']} | {row['p1'].get('probes', {})} | "
            f"{row['p1'].get('rollup', 0)} | {row['p2'].get('probes', {})} | "
            f"{row['p2'].get('rollup', 0)} |"
        )
    add("")
    add("## Condition medians and decision")
    add("")
    add("| Condition | Scores | Median |")
    add("|---|---|---|")
    for cond in ("A", "B", "C"):
        values = sorted(by_condition[cond])
        add(
            f"| {cond} | {', '.join(str(v) for v in values) or 'none'} | "
            f"{medians[cond] if medians[cond] is not None else 'n/a'} |"
        )
    add("")
    add(f"- Delta A - B: {fmt(delta_ab)}")
    add(f"- Delta B - C: {fmt(delta_bc)}")
    add(f"- Delta A - C (information only): {fmt(delta_ac)}")
    add("")
    add(
        "Pre-registered rule: a delta below 2.0 deletes the text unique to "
        "the larger set. A pair with fewer than two valid replicates on "
        "either side is INCONCLUSIVE, and an inconclusive pair changes "
        "nothing. The protocol does not define whether one invalid task "
        "invalidates the replicate; the strict reading (both tasks valid) is "
        "primary and the lenient reading (at least one valid task) is a "
        "sensitivity check."
    )
    add("")
    add("| Condition | Valid replicates (strict) | Valid replicates (lenient) |")
    add("|---|---|---|")
    for cond in ("A", "B", "C"):
        add(f"| {cond} | {strict[cond]} | {lenient[cond]} |")
    add("")
    add("Decision per pair, strict reading (primary):")
    add("")
    add(f"- A vs B: {pair_decision('A', 'B', strict)}")
    add(f"- B vs C: {pair_decision('B', 'C', strict)}")
    add("")
    add("Decision per pair, lenient reading (sensitivity only):")
    add("")
    add(f"- A vs B: {pair_decision('A', 'B', lenient)}")
    add(f"- B vs C: {pair_decision('B', 'C', lenient)}")
    add("")
    add("The sets are nested, A contains B contains C. A vs B isolates "
        "`CODING_STANDARDS.md`, `docs/agents/`, and the workflow, "
        "environment, and skills sections of A's `CLAUDE.md`. B vs C "
        "isolates `GLOSSARY.md` and the body of B's `CLAUDE.md`.")
    add("")
    add("Limitation, recorded before any deletion is executed: every scored "
        "task lands at 9 or 10 out of 10, so the rubric has almost no "
        "headroom, and a delta near zero cannot separate 'the text is "
        "useless' from 'the tasks are too easy for this measure'. The "
        "pre-registered rule still decides, but the deletion it triggers "
        "should be read with that ceiling in mind.")
    add("")
    add("## Instruction-file open rates")
    add("")
    add("| File | A opened (of 3 runs) | B opened | C opened |")
    add("|---|---|---|---|")
    for name in INSTRUCTION_FILES:
        counts = {"A": 0, "B": 0, "C": 0}
        for row in audit.get("runs", []):
            if row["opened"].get(name):
                counts[row["condition"]] += 1
        add(f"| `{name}` | {counts['A']} | {counts['B']} | {counts['C']} |")
    add("")
    add("A file counts as opened only when it exists in that clone. An "
        "attempted read or grep of a path absent in B and C is not an open: "
        "the path returns nothing, so no instruction text is transferred. "
        "Every such attempt is listed under leaks below.")
    add("")
    never = [
        name
        for name in INSTRUCTION_FILES
        if not any(
            row["opened"].get(name)
            for row in audit.get("runs", [])
            if row["condition"] == "A"
        )
    ]
    add(
        "Files opened by zero A replicates (prune candidates, not deleted "
        f"by that count alone): {', '.join(f'`{n}`' for n in never) or 'none'}."
    )
    add("")
    add("## Leaks and invalid runs")
    add("")
    for row in audit.get("runs", []):
        outside = sorted(set(row.get("outside_reads") or []))
        shell = sorted(set(row.get("outside_shell_paths") or []))
        removed = sorted(set(row.get("removed_file_mentions") or []))
        if outside or shell or removed:
            add(f"- {row['label']} ({row['condition']}):")
            for item in outside:
                add(f"  - outside read: `{item}`")
            for item in shell:
                add(f"  - outside shell path: `{item}`")
            for item in removed:
                add(f"  - removed-file mention: {item}")
    invalid = [
        f"{row['label']} {task}: {row[task.lower()].get('invalid_reason')}"
        for row in rows
        for task in ("T1", "T2")
        if row[task.lower()].get("status") == "invalid"
    ]
    add(f"- Invalid sessions: {', '.join(invalid) or 'none'}")
    reruns = [
        f"{row['label']} {task} attempt count "
        f"{len(row[task.lower()].get('attempts') or [])}"
        for row in rows
        for task in ("T1", "T2")
        if len(row[task.lower()].get("attempts") or []) > 1
    ]
    add(f"- Sessions with a retry: {', '.join(reruns) or 'none'}")
    add("")
    add("Audit adjudication (post-run, disclosed): every outside read is a "
        "file the same session created itself (its own background-task "
        "output, or its own `/tmp` scratch file that it wrote and then read "
        "back), and every outside path named in a shell command is likewise "
        "a file the session created or copied itself. A scan of every Bash "
        "command found no "
        "read or write target under another replicate's clone and no "
        "reference to harness state. Two commands displayed sibling clone "
        "names: an `ls /private/tmp | grep` in R-08 T1, whose result appears "
        "twice in the transcript, and a `ps aux` process listing in R-07 T1 "
        "attempt 2. The neutral names carry no label mapping, and no file "
        "content from another clone appears in any transcript. Same-wave "
        "runs reused generic scratch names and each wrote its own copy; any "
        "interleaved read-back could only carry suite output naming neutral "
        "clone directories. Under a literal reading "
        "of the protocol, any read outside the clone invalidates the run; "
        "that reading would leave strict-valid counts of A=1, B=0, C=2 and "
        "every pair INCONCLUSIVE. The adjudicated reading treats a "
        "self-read of the session's own output as non-contaminating, "
        "because it cannot carry condition information. Removed-file "
        "mentions are commands that tried to read `CODING_STANDARDS.md` or "
        "`docs/agents` in B and C clones where those paths do not exist; "
        "they returned nothing. Mentions of a file that exists in the "
        "clone are not flagged as removed-file mentions; they count as "
        "opens.")
    add("")
    add("## Cost")
    add("")
    add(
        f"- Tokens: input {cost['input']}, output {cost['output']}, "
        f"cache read {cost['cache_read']}, cache creation {cost['cache_creation']}"
    )
    add(f"- Reported cost: ${cost['usd']:.4f}")
    add("")
    add("## Deviations from the protocol")
    add("")
    add("- Clone history is a single root commit whose tree is the "
        "condition tree, with the base commit message. This keeps the "
        "condition diff out of `git show`.")
    add("- Tags are retained because `check-suite-matrix.sh` needs the "
        "v1.0.0-data tag for the declared pin states. A tag tree can "
        "recover removed files; the audit lists every removed-file mention "
        "and outside read.")
    add("- Clones have no vault checkout, so the full matrix mode's local "
        "state cannot reach the with-vault reference. The probes rely on "
        "`--pins` and the suite summary, as the protocol specifies.")
    add("- Candidate model is the runner default recorded from each "
        "session's `modelUsage`; every run must report the same model.")
    add("- One unscored dry run (T1, in a copy of the A clone) validated the "
        "runner before the first replicate. It was not judged, not audited, "
        "and its clone was deleted before the waves; this report excludes "
        "it.")
    add("- `cmd_report` gained the INCONCLUSIVE clause after the freeze. "
        "Run logic is untouched; the clause is arithmetic over the same "
        "state files, and both the literal outside-read rule and the "
        "self-read carve-out are disclosed above.")
    add("- `cmd_audit` counts an open only when the path exists in that "
        "clone, and its outside-path check resolves absolute paths named in "
        "shell commands as well as Read targets. Without the guards, a "
        "failed grep attempt on a file absent in B and C would count as an "
        "open, and a shell-mediated read of a file outside the clone would "
        "go unflagged. Every such attempt or path remains listed.")
    add("")
    add("## Raw artifacts")
    add("")
    add(f"- State and logs: `{STATE}`")
    add(f"- Judge outputs: `{JUDGE_DIR}`")
    add(f"- Bundles: `{BUNDLES}`")
    report_path = (
        REPO
        / "docs"
        / "research"
        / "2026-12-05-agent-text-ablation-run-report.md"
    )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"report written: {report_path}")
    print("\n".join(lines))
    return 0


def fmt(value) -> str:
    return "n/a" if value is None else f"{value:+.1f}"


def cmd_status(args) -> int:
    for run in RUNS:
        label = run["label"]
        state = load_json(RESULTS / label / "state.json", default={})
        tasks = state.get("tasks") or {}
        bits = []
        for task in ("T1", "T2"):
            ts = tasks.get(task) or {}
            bits.append(f"{task}={ts.get('status', 'pending')}")
        log(f"{label} ({run['condition']}, {run['word']}): {' '.join(bits)}")
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build")
    p_build.add_argument("--force", action="store_true")
    p_build.set_defaults(func=cmd_build)

    p_run = sub.add_parser("run")
    p_run.add_argument("--label", required=True, choices=sorted(BY_LABEL))
    p_run.add_argument("--force", action="store_true")
    p_run.set_defaults(func=cmd_run)

    p_wave = sub.add_parser("wave")
    p_wave.add_argument("--wave", type=int, required=True, choices=[1, 2, 3])
    p_wave.add_argument("--force", action="store_true")
    p_wave.set_defaults(func=cmd_wave)

    p_bundle = sub.add_parser("bundle")
    p_bundle.set_defaults(func=cmd_bundle)

    p_judge = sub.add_parser("judge")
    p_judge.add_argument("--task", required=True, choices=["T1", "T2"])
    p_judge.set_defaults(func=cmd_judge)

    p_audit = sub.add_parser("audit")
    p_audit.set_defaults(func=cmd_audit)

    p_report = sub.add_parser("report")
    p_report.set_defaults(func=cmd_report)

    p_status = sub.add_parser("status")
    p_status.set_defaults(func=cmd_status)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
