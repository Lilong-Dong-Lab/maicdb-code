#!/usr/bin/env python3
"""Acceptance check for canonical external-link reachability.

Reads the distinct ``url`` values from the frozen artifact and performs at
most three attempts per URL. Each attempt starts with HEAD and falls back
to a ranged GET when a third party rejects HEAD; a pass on any attempt
accepts the link, and the three-attempt window absorbs transient failures.

Usage:
    python scripts/check-external-links.py [--db db/maicdb.sqlite]

Stdlib only.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


OpenerLike = object


MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 1.0
TIMEOUT_SECONDS = 10.0
USER_AGENT = "MAIC-DB-external-link-acceptance/1.0"


@dataclass(frozen=True)
class CheckResult:
    """One URL's acceptance result and attempts used."""

    url: str
    attempts: int
    status: int | None
    error: str | None

    @property
    def reachable(self) -> bool:
        return self.status is not None and self.status < 400


def canonical_urls(db_path: Path) -> list[str]:
    """Distinct persisted artifact URLs in deterministic order."""
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as connection:
        rows = connection.execute(
            "SELECT DISTINCT url FROM external_reference_record ORDER BY url"
        ).fetchall()
    return [row[0] for row in rows]


def _acceptable_status(status: int) -> bool:
    return status < 400


def _open_once(
    url: str,
    opener: OpenerLike,
    method: str,
    timeout: float,
    header: tuple[str, str] | None,
) -> tuple[int | None, str | None]:
    headers = {"User-Agent": USER_AGENT}
    if header is not None:
        headers[header[0]] = header[1]
    request = urllib.request.Request(url, method=method, headers=headers)
    try:
        response = opener.open(request, timeout=timeout)
        with response:
            if _acceptable_status(response.status):
                return response.status, None
            return None, f"HTTP {response.status}"
    except urllib.error.HTTPError as error:
        if _acceptable_status(error.code):
            return error.code, None
        return None, f"HTTP {error.code}"
    except urllib.error.URLError as error:
        return None, str(error.reason)
    except TimeoutError:
        return None, "timeout"


def check_url(
    url: str,
    opener: OpenerLike | None = None,
    *,
    retry_delay: float = RETRY_DELAY_SECONDS,
) -> CheckResult:
    """Retry one URL at most three times; any 2xx/3xx result passes."""
    if not _safe_url(url):
        raise ValueError("all canonical URLs must be absolute HTTPS URLs")
    opener = opener or urllib.request.build_opener()
    last_error = "request failed"
    for attempt in range(1, MAX_ATTEMPTS + 1):
        status, error = _open_once(url, opener, "HEAD", TIMEOUT_SECONDS, None)
        if status is not None:
            return CheckResult(url, attempt, status, None)
        last_error = error or last_error
        status, error = _open_once(
            url, opener, "GET", TIMEOUT_SECONDS, ("Range", "bytes=0-0")
        )
        if status is not None:
            return CheckResult(url, attempt, status, None)
        last_error = error or last_error
        if attempt < MAX_ATTEMPTS:
            time.sleep(retry_delay)
    return CheckResult(url, MAX_ATTEMPTS, None, last_error or "request failed")


def _safe_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.netloc != ""


def check_urls(urls: list[str], *, max_workers: int = 32) -> list[CheckResult]:
    if not all(_safe_url(url) for url in urls):
        raise ValueError("all canonical URLs must be absolute HTTPS URLs")
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        return list(executor.map(check_url, urls))


def print_report(results: list[CheckResult]) -> int:
    for result in results:
        if result.reachable:
            print(f"PASS {result.status} {result.url} (attempt {result.attempts})")
        else:
            print(
                f"FAIL {result.url} after {result.attempts} attempts: {result.error}",
                file=sys.stderr,
            )
    print(
        f"RESULT: {sum(result.reachable for result in results)}/{len(results)} "
        "canonical external links reachable"
    )
    return 1 if any(not result.reachable for result in results) else 0


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        type=Path,
        default=repo_root / "db" / "maicdb.sqlite",
        help="path to the frozen artifact",
    )
    args = parser.parse_args()
    try:
        results = check_urls(canonical_urls(args.db))
    except (OSError, sqlite3.Error, ValueError) as error:
        print(f"check-external-links: {error}", file=sys.stderr)
        return 2
    return print_report(results)


if __name__ == "__main__":
    raise SystemExit(main())
