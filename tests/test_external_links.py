"""Offline tests for the external-link reachability acceptance script."""

from __future__ import annotations

import importlib.util
import sqlite3
import sys
import urllib.error
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check-external-links.py"
SPEC = importlib.util.spec_from_file_location("check_external_links", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
check_external_links = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = check_external_links
SPEC.loader.exec_module(check_external_links)
CheckResult = check_external_links.CheckResult


class _Response:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


class _TransientOpener:
    def __init__(self, errors: int, *, method: str = "HEAD"):
        self.errors = errors
        self.method = method
        self.calls = 0

    def open(self, request, timeout):
        self.calls += 1
        if self.calls <= self.errors:
            raise urllib.error.URLError("transient network failure")
        assert request.get_method() == self.method
        assert request.headers.get("User-agent") == (
            "MAIC-DB-external-link-acceptance/1.0"
        )
        assert timeout == 10.0
        return _Response()


def test_check_url_passes_within_three_attempts():
    opener = _TransientOpener(errors=2)
    result = check_external_links.check_url(
        "https://example.example/record",
        opener,
        retry_delay=0,
    )
    assert opener.calls == 3
    assert result == CheckResult(
        "https://example.example/record",
        2,
        200,
        None,
    )
    assert result.reachable


def test_check_url_fails_after_three_attempts():
    opener = _TransientOpener(errors=6, method="GET")
    result = check_external_links.check_url(
        "https://example.example/record",
        opener,
        retry_delay=0,
    )
    assert opener.calls == 6
    assert result.reachable is False
    assert result.status is None
    assert result.error == "transient network failure"


def test_canonical_urls_reads_distinct_frozen_urls(tmp_path: Path):
    db_path = tmp_path / "artifact.sqlite"
    with sqlite3.connect(db_path) as connection:
        connection.execute("CREATE TABLE external_reference_record (url TEXT)")
        connection.executemany(
            "INSERT INTO external_reference_record VALUES (?)",
            [("https://example.example/b",), ("https://example.example/a",), (
                "https://example.example/b",
            )],
        )
    assert check_external_links.canonical_urls(db_path) == [
        "https://example.example/a",
        "https://example.example/b",
    ]


def test_check_url_requires_https():
    with pytest.raises(ValueError, match="absolute HTTPS URLs"):
        check_external_links.check_url("http://example.example/record", retry_delay=0)
