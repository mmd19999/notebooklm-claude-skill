"""Interactive NotebookLM login.

Launches your installed Google Chrome (not bundled Chromium) as a normal
subprocess so Google's sign-in flow doesn't flag it as automation. Once
you've logged in, the script saves your session to auth.json.

Two completion modes:

  (default) interactive -- you press Enter in this terminal.
  --sentinel            -- the script waits for a file named .login-done
                           to appear in the project directory. Useful when
                           another process (e.g. a Claude Code session)
                           orchestrates the login and can `touch` the
                           sentinel file when you've confirmed login.

Cross-platform: macOS, Linux, Windows.

Usage:
    python auth.py                # interactive
    python auth.py --sentinel     # file-based signal
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Error as PWError
from playwright.sync_api import sync_playwright

PROJECT_DIR = Path(__file__).resolve().parent
AUTH_FILE = PROJECT_DIR / "auth.json"
PROFILE_DIR = PROJECT_DIR / ".chrome-profile"
SENTINEL = PROJECT_DIR / ".login-done"
CDP_PORT = 9222
NOTEBOOKLM_URL = "https://notebooklm.google.com"
SENTINEL_TIMEOUT_SECONDS = 1800  # 30 minutes


def find_chrome() -> str | None:
    """Return an absolute path to Google Chrome, or None if not found."""
    env = os.environ.get("CHROME_PATH")
    if env and Path(env).exists():
        return env

    system = platform.system()
    candidates: list[str] = []
    if system == "Darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            str(Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        ]
    elif system == "Windows":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            fr"{pf}\Google\Chrome\Application\chrome.exe",
            fr"{pf86}\Google\Chrome\Application\chrome.exe",
            fr"{local}\Google\Chrome\Application\chrome.exe" if local else "",
        ]
    else:  # Linux / other
        for name in ("google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser"):
            path = shutil.which(name)
            if path:
                return path
        candidates = [
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/opt/google/chrome/chrome",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
        ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def wait_for_cdp(port: int, timeout: float = 20.0) -> bool:
    """Poll the DevTools endpoint until Chrome is ready to accept connections."""
    import urllib.request

    start = time.time()
    url = f"http://127.0.0.1:{port}/json/version"
    while time.time() - start < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


def wait_for_sentinel(chrome_proc: subprocess.Popen) -> bool:
    """Poll for .login-done file. Returns True when it appears."""
    if SENTINEL.exists():
        SENTINEL.unlink()  # clear any stale sentinel
    start = time.time()
    while not SENTINEL.exists():
        if chrome_proc.poll() is not None:
            print("Chrome exited before login completed.", file=sys.stderr)
            return False
        if time.time() - start > SENTINEL_TIMEOUT_SECONDS:
            print("Timed out waiting for login sentinel.", file=sys.stderr)
            return False
        time.sleep(1.0)
    try:
        SENTINEL.unlink()
    except FileNotFoundError:
        pass
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="NotebookLM interactive login.")
    parser.add_argument(
        "--sentinel",
        action="store_true",
        help="Wait for a .login-done file instead of stdin Enter. Useful "
             "when the script is orchestrated by another process.",
    )
    args = parser.parse_args()

    chrome = find_chrome()
    if not chrome:
        print(
            "Could not find Google Chrome on this machine.\n"
            "Install it from https://www.google.com/chrome/ — or set the\n"
            "CHROME_PATH environment variable to the chrome executable path.",
            file=sys.stderr,
        )
        return 1

    PROFILE_DIR.mkdir(exist_ok=True)

    print(f"Launching Chrome: {chrome}", flush=True)
    chrome_proc = subprocess.Popen(
        [
            chrome,
            f"--remote-debugging-port={CDP_PORT}",
            f"--user-data-dir={PROFILE_DIR}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-session-crashed-bubble",
            f"{NOTEBOOKLM_URL}/?hl=en",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        if not wait_for_cdp(CDP_PORT):
            print("Chrome's DevTools port never came up.", file=sys.stderr)
            return 1

        if args.sentinel:
            print(
                "\nChrome is open at NotebookLM.\n"
                "1. Log in with your Google account.\n"
                "2. Wait until your notebooks grid is visible.\n"
                f"3. Create the sentinel file: touch {SENTINEL}\n"
                "   (If another tool is driving this install, it will create "
                "the sentinel when you confirm login.)\n",
                flush=True,
            )
            if not wait_for_sentinel(chrome_proc):
                return 1
        else:
            print(
                "\nChrome is open at NotebookLM.\n"
                "1. Log in with your Google account.\n"
                "2. Wait until your notebooks grid is visible.\n"
                "3. Come back here and press Enter.\n",
                flush=True,
            )
            try:
                input("Press Enter once logged in... ")
            except (EOFError, KeyboardInterrupt):
                print("Aborted.", file=sys.stderr)
                return 1

        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{CDP_PORT}")
            context = browser.contexts[0] if browser.contexts else None
            if context is None:
                print("No Chrome context found after CDP connect.", file=sys.stderr)
                return 1

            # Playwright's storage_state() doesn't work on CDP-attached default
            # contexts. Build the storage_state dict manually.
            try:
                cookies = context.cookies()
            except PWError as e:
                print(f"Failed to read cookies: {e}", file=sys.stderr)
                return 1

            origins = []
            seen = set()
            for pg in list(context.pages):
                try:
                    url = pg.url
                except PWError:
                    continue
                if not url.startswith("http"):
                    continue
                parsed = urlparse(url)
                origin = f"{parsed.scheme}://{parsed.netloc}"
                if origin in seen:
                    continue
                seen.add(origin)
                try:
                    local_storage = pg.evaluate(
                        "() => Object.keys(localStorage).map(k => "
                        "({name: k, value: localStorage.getItem(k)}))"
                    )
                except PWError:
                    continue
                if local_storage:
                    origins.append({"origin": origin, "localStorage": local_storage})

            AUTH_FILE.write_text(
                json.dumps({"cookies": cookies, "origins": origins}, indent=2)
            )
            print(
                f"\nSaved session to {AUTH_FILE}\n"
                f"  {len(cookies)} cookies, {len(origins)} origins\n"
                "You can close the Chrome window now.",
                flush=True,
            )
            browser.close()
        return 0
    finally:
        if chrome_proc.poll() is None:
            try:
                chrome_proc.terminate()
                chrome_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                chrome_proc.kill()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        sys.exit(130)
