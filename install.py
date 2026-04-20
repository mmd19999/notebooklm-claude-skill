"""Cross-platform installer for the NotebookLM Claude skill.

What this does:
  1. Verifies Python 3.10+.
  2. Creates a local virtualenv (.venv/) in this project directory.
  3. Installs Python dependencies.
  4. Downloads Chromium via Playwright (used for read/write operations
     after you've logged in; the login itself uses your real Chrome).
  5. Generates ~/.claude/skills/notebooklm/SKILL.md from the template,
     with absolute paths that match THIS install location.
  6. Prints the one remaining manual step: run `auth.py` to log in.

Works on macOS, Linux, and Windows.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

MIN_PY = (3, 10)
PROJECT_DIR = Path(__file__).resolve().parent
VENV_DIR = PROJECT_DIR / ".venv"
SKILL_TEMPLATE = PROJECT_DIR / "skill" / "SKILL.md.template"
SKILL_DIR = Path.home() / ".claude" / "skills" / "notebooklm"
SKILL_FILE = SKILL_DIR / "SKILL.md"
DEPS = ["playwright", "python-dotenv", "requests"]


def color(msg: str, c: str = "") -> str:
    codes = {"green": "32", "red": "31", "yellow": "33", "bold": "1"}
    if not c or not sys.stdout.isatty() or platform.system() == "Windows":
        return msg
    return f"\033[{codes[c]}m{msg}\033[0m"


def step(n: int, total: int, msg: str) -> None:
    print(color(f"[{n}/{total}] {msg}", "bold"))


def fail(msg: str) -> None:
    print(color(f"ERROR: {msg}", "red"), file=sys.stderr)
    sys.exit(1)


def venv_python() -> Path:
    """Path to the Python inside our venv, cross-platform."""
    if platform.system() == "Windows":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def find_chrome() -> str | None:
    """Same logic as auth.py — used here only to warn, not to fail."""
    env = os.environ.get("CHROME_PATH")
    if env and Path(env).exists():
        return env
    system = platform.system()
    if system == "Darwin":
        p = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        return p if Path(p).exists() else None
    if system == "Windows":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        for c in (
            fr"{pf}\Google\Chrome\Application\chrome.exe",
            fr"{pf86}\Google\Chrome\Application\chrome.exe",
        ):
            if Path(c).exists():
                return c
        return None
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    return None


def main() -> int:
    TOTAL = 6

    # ------------- 1. Python version -------------
    step(1, TOTAL, "Checking Python version")
    if sys.version_info < MIN_PY:
        fail(
            f"Python {MIN_PY[0]}.{MIN_PY[1]}+ required, you have "
            f"{sys.version_info.major}.{sys.version_info.minor}. "
            "Install a newer Python from https://python.org and re-run."
        )
    print(f"    Python {sys.version.split()[0]} OK")

    # ------------- 2. Chrome check (warn only) -------------
    step(2, TOTAL, "Checking for Google Chrome (used for login)")
    chrome = find_chrome()
    if chrome:
        print(f"    Found Chrome at {chrome}")
    else:
        print(color(
            "    Chrome not found at the usual locations. You can still "
            "install now, but auth.py will fail until Chrome is installed "
            "or CHROME_PATH is set.",
            "yellow",
        ))

    # ------------- 3. Create venv -------------
    step(3, TOTAL, f"Creating virtualenv at {VENV_DIR}")
    if VENV_DIR.exists():
        print("    .venv already exists — reusing")
    else:
        try:
            subprocess.check_call([sys.executable, "-m", "venv", str(VENV_DIR)])
        except subprocess.CalledProcessError as e:
            fail(f"venv creation failed: {e}")

    # ------------- 4. Install Python deps -------------
    step(4, TOTAL, "Installing Python dependencies")
    py = str(venv_python())
    try:
        subprocess.check_call([py, "-m", "pip", "install", "--upgrade", "pip"])
        subprocess.check_call([py, "-m", "pip", "install", *DEPS])
    except subprocess.CalledProcessError as e:
        fail(f"pip install failed: {e}")

    # ------------- 5. Install Playwright Chromium -------------
    step(5, TOTAL, "Installing Playwright Chromium (~150 MB, one-time)")
    try:
        subprocess.check_call([py, "-m", "playwright", "install", "chromium"])
    except subprocess.CalledProcessError as e:
        fail(f"playwright install failed: {e}")

    # ------------- 6. Write the skill file -------------
    step(6, TOTAL, f"Installing skill to {SKILL_FILE}")
    if not SKILL_TEMPLATE.exists():
        fail(f"Skill template missing: {SKILL_TEMPLATE}")
    template = SKILL_TEMPLATE.read_text(encoding="utf-8")

    # Paths used inside SKILL.md — different on Windows vs POSIX.
    python_path = str(venv_python())
    project_path = str(PROJECT_DIR)
    rendered = (
        template.replace("{{PYTHON_PATH}}", python_path)
                .replace("{{PROJECT_PATH}}", project_path)
    )
    SKILL_DIR.mkdir(parents=True, exist_ok=True)
    SKILL_FILE.write_text(rendered, encoding="utf-8")
    print(f"    Wrote {SKILL_FILE}")

    # ------------- Done -------------
    print()
    print(color("Install complete.", "green"))
    print()
    print("One manual step left — log in to NotebookLM:")
    if platform.system() == "Windows":
        print(f"    {venv_python()} {PROJECT_DIR / 'auth.py'}")
    else:
        print(f"    {venv_python()} {PROJECT_DIR / 'auth.py'}")
    print()
    print(
        "Chrome will open at notebooklm.google.com. Log in with the Google\n"
        "account you want Claude to read notebooks from, wait for your\n"
        "notebooks grid, then press Enter in this terminal.\n"
    )
    print(
        "After that, open Claude Code in any directory and mention\n"
        "NotebookLM — the skill will trigger automatically.\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
