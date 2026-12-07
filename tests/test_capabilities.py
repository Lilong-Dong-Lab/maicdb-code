"""Capability-probe tests (ADR-0008, candidate 4, 2026-12-07).

All fixtures are SYNTHETIC (no real-data provenance): throwaway git
directories built in ``tmp_path`` — the 12 canonical channel directories
as bare ``mkdir``s (``has_channel_dirs`` is a presence census), a
``README.md`` for the READ-based readability probe, and an annotated
synthetic tag ``data-vT``. Every probe call passes an explicit
``vault=<tmp path>``, so the real sibling vault, ``$MAICDB_VAULT``, and
the code-side freeze manifest's tag value can never change an outcome:
the new test count is state-independent (local/novault/notag) by
construction. Fixture style mirrors ``tests/test_freeze_manifest.py``.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from maicdb.capabilities import (BROKEN, LOCAL, NOTAG, NOVAULT, Capabilities,
                                 capabilities, main)
from maicdb.vault import CHANNEL_DIRS, load_freeze_manifest

TAG = "data-vT"


def _git(repo, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True,
                   capture_output=True, text=True)


def _commit(repo) -> None:
    _git(repo, "-c", "user.email=test@example.com",
         "-c", "user.name=test", "commit", "-q", "-m", "synthetic capability fixture")


def _fake_vault(tmp_path, *, tag=None, readme=True, drop_channel=None) -> Path:
    """A synthetic vault directory under ``tmp_path``.

    ``readme=False`` omits README.md — the READ probe (``FrozenVault
    .readable``, quirk 8) then fails on a missing tracked file, the same
    OSError class a TCC-locked tree raises. A stub ``data/NOTES.md``
    keeps the commit non-empty so the directory is still a git repository
    and rule 2 (not rule 3) is what fires. ``drop_channel`` removes one
    of the 12 channel directories — the mangled-corpora signature
    (2026-11-03 incident).
    """
    vault = tmp_path / "vault"
    (vault / "data").mkdir(parents=True)
    for ch in CHANNEL_DIRS:
        (vault / "data" / ch).mkdir()
    if drop_channel is not None:
        (vault / "data" / drop_channel).rmdir()
    if readme:
        (vault / "README.md").write_text("synthetic capability fixture\n",
                                         encoding="utf-8")
    else:
        (vault / "data" / "NOTES.md").write_text("keeps the commit non-empty\n",
                                                 encoding="utf-8")
    _git(vault, "init", "-q")
    # Repo-local identity before any commit or tag: CI runners have no git
    # identity, and annotated tags exit 128 on a strict-ident host
    # (same lesson as tests/test_freeze_manifest.py, 2026-11-16).
    _git(vault, "config", "user.email", "test@example.com")
    _git(vault, "config", "user.name", "test")
    _git(vault, "add", "-A")
    _commit(vault)
    if tag:
        _git(vault, "tag", "-a", tag, "-m", "synthetic freeze")
    return vault


def _assert_reasons_shape(caps: Capabilities, n: int) -> None:
    """reasons: a tuple of n non-empty one-sentence strings; empty exactly
    for local."""
    assert isinstance(caps.reasons, tuple)
    assert len(caps.reasons) == n
    for r in caps.reasons:
        assert isinstance(r, str) and r and r.endswith(".")
    assert (caps.suite_state == LOCAL) == (n == 0)


# --------------------------------------------------------------------------- #
# Precedence table rules 1-6
# --------------------------------------------------------------------------- #
def test_absent_path_grades_novault(tmp_path):
    """Rule 1: an absent path is novault; every vault-side grade is the
    unprobed False (the manifest is code-side but unreached before rule 1
    decides), and the tag source resolves to None."""
    caps = capabilities(vault=tmp_path / "missing")
    assert caps.suite_state == NOVAULT
    assert caps.path == tmp_path / "missing"
    assert caps.found is False
    assert caps.readable is False
    assert caps.git_repo is False
    assert caps.manifest_ok is False
    assert caps.channel_dirs_ok is False
    assert caps.tag_present is False
    assert caps.tag is None
    assert caps.freeze_manifest is None
    _assert_reasons_shape(caps, 1)


def test_plain_dir_without_git_is_broken(tmp_path):
    """Rule 3: a readable plain directory is not a git repository -> broken.
    The channel-dir census still runs (the tree is readable) and fails too,
    so reasons carries both failed checks in precedence order."""
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "README.md").write_text("plain dir\n", encoding="utf-8")
    caps = capabilities(vault=vault)
    assert caps.suite_state == BROKEN
    assert caps.found is True and caps.readable is True
    assert caps.git_repo is False
    assert caps.manifest_ok is True  # code-side contract, path exists
    assert caps.channel_dirs_ok is False
    assert caps.tag_present is False
    _assert_reasons_shape(caps, 2)


def test_git_repo_without_the_freeze_tag_is_notag(tmp_path):
    """Rule 6: a usable vault whose freeze tag is absent (the shallow
    no-tags clone shape) -> notag. The tag source falls back to the
    code-side manifest's freeze_tag, which the synthetic repo never has."""
    vault = _fake_vault(tmp_path)
    caps = capabilities(vault=vault)
    assert caps.suite_state == NOTAG
    assert caps.found is True and caps.readable is True
    assert caps.git_repo is True
    assert caps.manifest_ok is True
    assert caps.channel_dirs_ok is True
    assert caps.tag == load_freeze_manifest()[0]["freeze_tag"]
    assert caps.tag_present is False
    assert caps.freeze_manifest is not None
    _assert_reasons_shape(caps, 1)


def test_tagged_repo_grades_local(tmp_path):
    """Rule 7: every probe passes -> local with empty reasons."""
    vault = _fake_vault(tmp_path, tag=TAG)
    caps = capabilities(vault=vault, tag=TAG)
    assert caps.suite_state == LOCAL
    assert caps.found is True and caps.readable is True
    assert caps.git_repo is True
    assert caps.manifest_ok is True
    assert caps.channel_dirs_ok is True
    assert caps.tag == TAG and caps.tag_present is True
    assert caps.freeze_manifest is not None
    _assert_reasons_shape(caps, 0)


def test_tagged_repo_missing_channel_dir_is_broken(tmp_path):
    """Rule 5: one missing channel directory is the mangled-corpora
    signature (2026-11-03) -> broken, even with the tag present."""
    vault = _fake_vault(tmp_path, tag=TAG, drop_channel="asic")
    caps = capabilities(vault=vault, tag=TAG)
    assert caps.suite_state == BROKEN
    assert caps.found is True and caps.readable is True
    assert caps.git_repo is True and caps.tag_present is True
    assert caps.channel_dirs_ok is False
    _assert_reasons_shape(caps, 1)


def test_repo_without_readable_readme_is_broken(tmp_path):
    """Rule 2: a present directory whose README read fails (missing file
    here, TCC EPERM in the wild — quirk 8) -> broken. Downstream probes
    do not run, so git_repo/channel_dirs_ok/tag_present pin the unprobed
    False; reasons carries only the readability sentence."""
    vault = _fake_vault(tmp_path, tag=TAG, readme=False)
    caps = capabilities(vault=vault, tag=TAG)
    assert caps.suite_state == BROKEN
    assert caps.found is True and caps.readable is False
    assert caps.git_repo is False
    assert caps.channel_dirs_ok is False
    assert caps.tag_present is False
    assert caps.manifest_ok is True  # code-side, path exists
    _assert_reasons_shape(caps, 1)


def test_manifest_unloadable_is_broken(tmp_path, monkeypatch):
    """Rule 4: the code-side freeze manifest failing to load is broken —
    a contract problem, not an environment grade. The stub raises where
    ``capabilities`` calls the seam's loader; the message lands in the
    reason sentence."""
    def boom(path=None):
        raise RuntimeError("synthetic manifest failure for the probe test")

    monkeypatch.setattr("maicdb.capabilities.load_freeze_manifest", boom)
    vault = _fake_vault(tmp_path, tag=TAG)
    caps = capabilities(vault=vault)  # no explicit tag: the source was the manifest
    assert caps.suite_state == BROKEN
    assert caps.manifest_ok is False
    assert caps.freeze_manifest is None
    assert caps.tag is None and caps.tag_present is False
    assert caps.channel_dirs_ok is True  # the vault itself is fine
    _assert_reasons_shape(caps, 1)
    assert "synthetic manifest failure" in caps.reasons[0]


# --------------------------------------------------------------------------- #
# Fall-through, tag source, state independence, argument validation, CLI
# --------------------------------------------------------------------------- #
def test_compound_failure_falls_through_to_broken(tmp_path):
    """A state matching no pinned configuration is broken: a notag-shaped
    vault that ALSO fails the channel-dir census lands in broken (rule 5),
    never in the lower-precedence notag (rule 6). Both checks genuinely
    failed, so reasons carries both sentences in precedence order."""
    vault = _fake_vault(tmp_path, drop_channel="trek-2")
    caps = capabilities(vault=vault)
    assert caps.suite_state == BROKEN
    assert caps.tag_present is False and caps.channel_dirs_ok is False
    _assert_reasons_shape(caps, 2)
    assert "channel directories" in caps.reasons[0]
    assert "not resolvable" in caps.reasons[1]


def test_explicit_tag_overrides_the_manifest_freeze_tag(tmp_path):
    """Tag source: an explicit ``tag=`` wins over the code-side manifest's
    freeze_tag — both directions."""
    vault = _fake_vault(tmp_path, tag=TAG)
    with_explicit = capabilities(vault=vault, tag=TAG)
    assert with_explicit.tag == TAG and with_explicit.tag_present is True
    assert with_explicit.suite_state == LOCAL
    from_manifest = capabilities(vault=vault)
    assert from_manifest.tag == load_freeze_manifest()[0]["freeze_tag"]
    assert from_manifest.tag != TAG and from_manifest.tag_present is False
    assert from_manifest.suite_state == NOTAG


def test_tagged_repo_turned_tagless_is_notag(tmp_path):
    """Deleting the tag a checkout was probed with turns local into notag:
    the tag string stays (explicit source), the resolution flips."""
    vault = _fake_vault(tmp_path, tag=TAG)
    assert capabilities(vault=vault, tag=TAG).suite_state == LOCAL
    _git(vault, "tag", "-d", TAG)
    caps = capabilities(vault=vault, tag=TAG)
    assert caps.suite_state == NOTAG
    assert caps.tag == TAG and caps.tag_present is False
    _assert_reasons_shape(caps, 1)


def test_explicit_vault_beats_the_env_var(tmp_path, monkeypatch):
    """State independence: an explicit vault path outranks $MAICDB_VAULT,
    so these tests are immune to the real sibling vault in every suite
    state (the count the ci.yml pins carry is state-independent)."""
    monkeypatch.setenv("MAICDB_VAULT", "/nonexistent")
    vault = _fake_vault(tmp_path, tag=TAG)
    caps = capabilities(vault=vault, tag=TAG)
    assert caps.suite_state == LOCAL
    assert caps.path == vault


def test_non_string_tag_raises_typeerror(tmp_path):
    """The module's only raise is on an invalid argument — environment
    findings never raise (design boundary, ADR-0008)."""
    vault = _fake_vault(tmp_path, tag=TAG)
    with pytest.raises(TypeError, match="tag must be a string"):
        capabilities(vault=vault, tag=123)


def test_cli_prints_suite_state_and_stable_keys(tmp_path, capsys):
    """``main`` prints one line "<suite_state> <json>" whose keys are the
    ten stable additive-only keys, in the declared order."""
    vault = _fake_vault(tmp_path, tag=TAG)
    main(vault=vault, tag=TAG)
    line = capsys.readouterr().out
    assert line.endswith("\n") and line.count("\n") == 1
    label, payload = line.split(" ", 1)
    assert label == LOCAL
    data = json.loads(payload)
    assert list(data) == ["path", "found", "readable", "git_repo",
                          "manifest_ok", "channel_dirs_ok", "tag",
                          "tag_present", "suite_state", "reasons"]
    assert data["suite_state"] == LOCAL and data["tag"] == TAG
    assert data["path"] == str(vault)
    assert data["found"] is True and data["reasons"] == []
    assert all(isinstance(data[k], bool) for k in
               ("found", "readable", "git_repo", "manifest_ok",
                "channel_dirs_ok", "tag_present"))
