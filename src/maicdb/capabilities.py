"""Capability probes — graded observation of the runtime environment.

Detection only (architecture-review candidate 4, ADR-0008): this module
observes what the environment can currently provide and reports it as
grades; the CALLER keeps policy (a test skips, a loader fails loudly, a
CLI errors). Nothing here skips, swallows, or raises for an environment
finding — the only raise is on an invalid argument (a non-string
``tag``). Every read is live: no cache, no state — the suite matrix
manufactures states per command (``MAICDB_VAULT=/nonexistent``), and a
cache would poison the derived pins.

Layer on the vault seam: the import direction is ``capabilities.py`` ->
``vault.py``, never the reverse. Probes compose the seam only —
:func:`~maicdb.vault.resolve_vault` for the path,
:meth:`~maicdb.vault.FrozenVault.readable` (READ-based, quirk 8) and
:meth:`~maicdb.vault.FrozenVault.has_channel_dirs` for the corpus,
:func:`~maicdb.vault.load_freeze_manifest` for the code-side input
contract (``db/freeze-manifest.json``, ADR-0007) — plus two quiet
``git rev-parse`` subprocesses (repository detection and
``refs/tags/<tag>`` resolution).

Vocabulary (drafted in the 2026-12-04 candidate-4 design session as
GLOSSARY.md edits that never landed there — PR #113 deleted the file
before they were committed; this docstring is their first committed
home):

Capability: a graded observation of what the environment can currently
provide: whether a vault checkout is present, readable, a git repository,
has the freeze tag, and has a loadable freeze manifest. A capability
reports; the caller chooses the policy (skip, fail loudly, or proceed).
Avoid: check (that is the caller's decision on a capability).

Suite state: one of the environment configurations the test suite is
validated against: local (vault present and usable), novault (no vault
checkout), notag (vault present but its freeze tag absent, e.g. a shallow
no-tags clone), or broken (a vault checkout present but unusable —
unreadable, not a git repo, or mangled corpora). Each pinned state has a
declared test-summary pin; broken is a red failure, never a skip, and any
state that matches no pinned state is broken. Avoid: mode, environment
(too broad).

Grading is fixed and total. Probes run in precedence order, each behind
its physical precondition: the path must exist before a README can be
opened; a tree must be readable before ``data/`` can be listed; a git
repository is needed before a tag can resolve. The freeze manifest is
code-side, so it loads whenever a vault path exists at all, independent
of the vault's own state. A probe that does not run grades False — an
unprobed False means "the environment cannot currently provide this",
NOT "probed and failed"; :attr:`Capabilities.reasons` distinguishes the
two (one sentence per failed check, in precedence order, empty exactly
for ``local``).
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from maicdb.vault import (CHANNEL_DIRS, FrozenVault, load_freeze_manifest,
                          resolve_vault)

__all__ = ["BROKEN", "LOCAL", "NOTAG", "NOVAULT", "Capabilities",
           "capabilities", "main"]

#: Suite-state labels — plain strings speaking exactly what the matrix
#: and the ci.yml pins say. Not StrEnum and not ``enums.py`` members:
#: ``maicdb.enums`` is the DB-vocabulary authority, a different concern.
LOCAL = "local"
NOVAULT = "novault"
NOTAG = "notag"
BROKEN = "broken"


@dataclass(frozen=True)
class Capabilities:
    """Graded capability report for one resolved vault path.

    ``reasons`` carries one sentence per failed check in precedence order
    and is empty exactly when :attr:`suite_state` is ``local``. An
    unprobed grade is False (see the module docstring); ``reasons`` is
    what separates "cannot provide" from "probed and failed".
    """

    path: Path
    found: bool
    readable: bool
    git_repo: bool
    manifest_ok: bool
    channel_dirs_ok: bool
    tag_present: bool
    tag: str | None
    freeze_manifest: dict | None
    reasons: tuple[str, ...]

    @property
    def suite_state(self) -> str:
        """The derived convenience label — the precedence table, rule by
        rule (ADR-0008; first match wins). Rules 2-5 all yield ``broken``:
        a present-but-unusable checkout is a red failure, never a skip."""
        if not self.found:
            return NOVAULT  # rule 1: path absent / not a directory
        if not self.readable:
            return BROKEN  # rule 2: present but the READ probe fails
        if not self.git_repo:
            return BROKEN  # rule 3: readable but not a git repository
        if not self.manifest_ok:
            return BROKEN  # rule 4: code-side contract unloadable
        if not self.channel_dirs_ok:
            return BROKEN  # rule 5: mangled corpora (2026-11-03 signature)
        if not self.tag_present:
            return NOTAG  # rule 6: refs/tags/<tag> missing
        return LOCAL  # rule 7


def _git_ok(vault: Path, *args: str) -> bool:
    """Quiet git probe: True iff the command exits 0. stdio captured
    (quirk 11); a missing git binary grades False instead of raising."""
    try:
        return subprocess.run(["git", "-C", str(vault), *args],
                              capture_output=True, check=False).returncode == 0
    except OSError:
        return False


def capabilities(vault: str | Path | None = None,
                 tag: str | None = None) -> Capabilities:
    """Probe the environment and return its graded :class:`Capabilities`.

    ``vault`` follows the seam's discovery order (explicit argument wins,
    then ``$MAICDB_VAULT``, then the sibling checkout);
    ``tag`` is the tag source override — an explicit ``tag`` wins, else
    the freeze manifest's ``freeze_tag`` when the manifest loaded, else
    :data:`None`. Raises only on an invalid argument; every environment
    finding is a grade, never an exception.
    """
    if tag is not None and not isinstance(tag, str):
        raise TypeError(f"tag must be a string or None, got {type(tag).__name__}")
    path = resolve_vault(vault)
    fv = FrozenVault(path)
    reasons: list[str] = []

    found = path.is_dir()
    readable = found and fv.readable()
    git_repo = readable and _git_ok(path, "rev-parse", "--git-dir")

    # Code-side contract (db/freeze-manifest.json): loads whenever a vault
    # path exists at all, independent of the vault's own state. Loaded
    # once; the same dict backs the tag fallback below.
    manifest_ok = False
    freeze_manifest = None
    manifest_problem = ""
    if found:
        try:
            freeze_manifest, _sha = load_freeze_manifest()
            manifest_ok = True
        except (RuntimeError, OSError, ValueError) as exc:
            manifest_problem = str(exc).splitlines()[0]

    channel_dirs_ok = readable and fv.has_channel_dirs()

    resolved_tag = tag if tag is not None else (
        freeze_manifest.get("freeze_tag")
        if freeze_manifest is not None else None)
    tag_present = bool(git_repo and resolved_tag is not None
                       and _git_ok(path, "rev-parse", "--verify",
                                   f"refs/tags/{resolved_tag}"))

    if not found:
        reasons.append(f"vault checkout not found at {path}.")
    if found and not readable:
        reasons.append(f"vault checkout at {path} is not readable "
                       "(the README read probe failed).")
    if readable and not git_repo:
        reasons.append(f"vault checkout at {path} is not a git repository "
                       "(git rev-parse --git-dir failed).")
    if found and not manifest_ok:
        reasons.append(f"the freeze manifest failed to load: "
                       f"{manifest_problem}.")
    if readable and not channel_dirs_ok:
        missing = [ch for ch in CHANNEL_DIRS if not (path / "data" / ch).is_dir()]
        reasons.append(f"vault checkout at {path} is missing channel "
                       f"directories: {', '.join(missing)}.")
    if git_repo and resolved_tag is not None and not tag_present:
        reasons.append(f"freeze tag {resolved_tag!r} is not resolvable in "
                       f"the vault (refs/tags/{resolved_tag} missing).")

    return Capabilities(path=path, found=found, readable=readable,
                        git_repo=git_repo, manifest_ok=manifest_ok,
                        channel_dirs_ok=channel_dirs_ok,
                        tag_present=tag_present, tag=resolved_tag,
                        freeze_manifest=freeze_manifest,
                        reasons=tuple(reasons))


def main(vault: str | Path | None = None, tag: str | None = None) -> None:
    """Print one line: ``<suite_state> <json>``. The JSON keys are stable
    and additive-only, in the declared order (path, found, readable,
    git_repo, manifest_ok, channel_dirs_ok, tag, tag_present, suite_state,
    reasons) — new keys append, existing keys never move or vanish."""
    caps = capabilities(vault, tag)
    payload = {
        "path": str(caps.path),
        "found": caps.found,
        "readable": caps.readable,
        "git_repo": caps.git_repo,
        "manifest_ok": caps.manifest_ok,
        "channel_dirs_ok": caps.channel_dirs_ok,
        "tag": caps.tag,
        "tag_present": caps.tag_present,
        "suite_state": caps.suite_state,
        "reasons": list(caps.reasons),
    }
    print(f"{caps.suite_state} {json.dumps(payload)}")


if __name__ == "__main__":
    main()
