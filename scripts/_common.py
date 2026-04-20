"""Shared helpers for NotebookLM CLI scripts.

All scripts import this for:
  - authenticated browser context (loads auth.json)
  - consistent error format (JSON to stdout/stderr)
  - logged-out detection
"""
from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from playwright.sync_api import BrowserContext, sync_playwright

PROJECT_DIR = Path(__file__).resolve().parent.parent
AUTH_FILE = PROJECT_DIR / "auth.json"
NOTEBOOKLM_BASE = "https://notebooklm.google.com"


def die(error: str, hint: str = "", **extra) -> None:
    """Print a JSON error to stderr and exit non-zero."""
    payload = {"error": error}
    if hint:
        payload["hint"] = hint
    payload.update(extra)
    print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
    sys.exit(1)


def require_auth() -> None:
    if not AUTH_FILE.exists():
        die(
            "auth_missing",
            hint="Run `python auth.py` once to log in.",
            path=str(AUTH_FILE),
        )


@contextmanager
def browser_context(headless: bool = True) -> Iterator[BrowserContext]:
    """Open an authenticated Playwright context."""
    require_auth()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(
            storage_state=str(AUTH_FILE),
            locale="en-US",
            viewport={"width": 1400, "height": 900},
        )
        try:
            yield context
        finally:
            context.close()
            browser.close()


def check_logged_in(page) -> None:
    """Abort with a clear error if the session got bounced to Google login."""
    url = page.url or ""
    if "accounts.google.com" in url or "ServiceLogin" in url:
        die(
            "not_logged_in",
            hint="Session expired. Re-run `python auth.py` to refresh auth.json.",
            url=url,
        )


def goto_notebooklm(page, path: str = "/") -> None:
    """Navigate to a NotebookLM path and wait for the SPA to settle.

    Appends ?hl=en to force the English UI regardless of the logged-in
    account's Google language setting. Scripts use English aria-labels as
    their primary selector, with Turkish as a bilingual fallback.
    """
    sep = "&" if "?" in path else "?"
    url = f"{NOTEBOOKLM_BASE}{path}{sep}hl=en"
    page.goto(url, wait_until="domcontentloaded")
    # NotebookLM is a heavy SPA; we need time for the client-side render.
    page.wait_for_timeout(4500)
    check_logged_in(page)


def out_json(payload) -> None:
    """Emit canonical success JSON to stdout."""
    print(json.dumps(payload, ensure_ascii=False, indent=2))
