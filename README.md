# notebooklm-claude-skill

Bring your personal Google NotebookLM notebooks to Claude Code as a first-
class tool. Claude can list your notebooks, ask questions against their
sources, extract full source text (web pages, PDFs, YouTube transcripts),
add URL sources, and create new notebooks — all driven from any Claude
Code session on your machine.

NotebookLM has no public consumer API, so this uses Playwright against the
real web UI with a persisted Chrome session you log in to once.

> ⚠️ **Unofficial automation.** This drives NotebookLM's web UI and is not
> affiliated with or endorsed by Google. Google's TOS discourages consumer-
> service automation, and in theory they could flag accounts. See the
> [Risk section](#risk) before using your primary Google account.

## Quickstart via Claude Code (recommended)

If you have [Claude Code](https://www.claude.com/product/claude-code) installed,
the fastest path is to let Claude do the install. Open Claude Code in the
folder where you want the toolkit to live and paste this prompt:

````
Install https://github.com/mmd19999/notebooklm-claude-skill here so I can
use my Google NotebookLM notebooks from Claude Code.

Do everything end-to-end:

1. `git clone` the repo into the current directory (so a
   `notebooklm-claude-skill/` folder is created here). If that folder
   already exists, `cd` into it and `git pull` instead.
2. `cd` into the repo and run `python install.py` (on Windows try `py`
   if `python` isn't on PATH). This creates the venv, installs
   Playwright + Chromium, and writes the skill file to
   `~/.claude/skills/notebooklm/SKILL.md`.
3. Run `auth.py` in sentinel mode as a BACKGROUND task:
     macOS/Linux: `.venv/bin/python auth.py --sentinel`
     Windows:     `.venv\Scripts\python.exe auth.py --sentinel`
   Chrome will open at notebooklm.google.com. Tell me to log in and
   say "done" when I see my notebooks grid.
4. When I say "done", create the sentinel file:
     `touch notebooklm-claude-skill/.login-done`
   (Windows: `type nul > notebooklm-claude-skill\.login-done`)
   auth.py will save the session and exit.
5. Verify by running
     `.venv/bin/python scripts/list_notebooks.py`
   and show me the first 5 notebook titles.

Rules:
- Do NOT try to log in to Google yourself — that's my job.
- If anything fails (Python missing, Chrome in unusual path, firewall
  blocking, etc.), investigate and fix the root cause. Don't loop on
  the same failing command.
- Never put auth.json, .chrome-profile, or .venv in a cloud-synced folder.

Security note: this uses browser automation against my Google account.
Before proceeding, remind me I should ideally use a dedicated Google
account rather than my primary one. Pause briefly in case I want to
switch accounts first.
````

Claude will handle OS differences, missing prereqs, and setup errors
dynamically. After it finishes, mention NotebookLM in any future Claude
Code session and the skill auto-triggers.

## Quickstart (manual)

Requirements:
- **Python 3.10+** ([python.org](https://www.python.org/downloads/) — on Windows, tick "Add python.exe to PATH" in the installer)
- **Google Chrome** installed (used only for the one-time login)
- **Claude Code** ([install](https://www.claude.com/product/claude-code))

```bash
git clone https://github.com/mmd19999/notebooklm-claude-skill.git
cd notebooklm-claude-skill
python install.py
```

The installer creates a venv, installs Playwright + Chromium, and writes
the skill file to `~/.claude/skills/notebooklm/SKILL.md` with absolute
paths that match your install location.

Then run the one-time login:

```bash
# macOS / Linux
.venv/bin/python auth.py

# Windows (PowerShell or CMD)
.venv\Scripts\python.exe auth.py
```

Chrome opens at NotebookLM. Log in with the account you want Claude to
read notebooks from, wait for the notebooks grid, then press **Enter** in
the terminal.

That's it. Open Claude Code anywhere on your machine and mention
NotebookLM — the skill auto-triggers.

### Windows notes

- If `python install.py` says "not recognized", Python wasn't added to PATH.
  Either reinstall Python with the PATH checkbox enabled, or invoke it as
  `py install.py` (Windows' Python launcher).
- If Chrome is installed to a non-standard location, set
  `CHROME_PATH` to its `chrome.exe` before running `auth.py`:
  ```powershell
  $env:CHROME_PATH = "D:\Apps\Chrome\chrome.exe"
  .venv\Scripts\python.exe auth.py
  ```
- The first time `auth.py` runs, Windows Firewall may prompt to allow
  Chrome's DevTools port (127.0.0.1:9222). Allow for "Private networks".

## What it does

Six commands, all callable via the skill:

| Script | Purpose |
|---|---|
| `list_notebooks.py` | Enumerate your notebooks (id, title, source count, last modified) |
| `list_sources.py` | Sources in a notebook (id, title, type) |
| `query_notebook.py` | Ask a question, get a grounded answer with citations |
| `get_source_content.py` | Extract the full processed text of a source |
| `add_source.py` | Add a URL (web page or YouTube) as a source |
| `create_notebook.py` | Create an empty notebook with a title |

All scripts emit JSON on stdout and non-zero exit on error.

## Example interactions with Claude

Once installed, you can say things like:
- *"List my NotebookLM notebooks that mention 'sales'."*
- *"Ask my 'Alex Hormozi' notebook for the three best tips on pricing."*
- *"Pull the transcript of source X from my onboarding notebook and save it to /tmp/t.txt."*
- *"Add this Hacker News article to my reading-list notebook."*

Claude will invoke the right script automatically using the installed skill.

## What it will NOT do

Baked into the skill as safety scope:

- Change notebook sharing / ACLs (refused)
- Delete notebooks, sources, or notes (not implemented — use the UI)
- Manage your NotebookLM PRO / Google One subscription
- Touch any Google service other than NotebookLM, even though the cookies
  would technically allow it

## Re-auth

If a script returns `{"error": "not_logged_in"}`:

```bash
rm -f auth.json
# macOS / Linux
.venv/bin/python auth.py
# Windows
.venv\Scripts\python.exe auth.py
```

The dedicated Chrome profile at `.chrome-profile/` keeps your Google
session, so you usually won't re-enter your password.

## Maintenance

NotebookLM's DOM uses Angular Material with auto-generated class names.
Scripts key off stable anchors:

- `aria-label` values (English primary, Turkish fallback — scripts append
  `?hl=en` to force English UI regardless of account language)
- Custom element tag names (`source-picker`, `chat-message`, `source-viewer`,
  `paragraph-element-view`)
- Button IDs following the `source-item-more-button-<uuid>` pattern
- `button.source-stretched-button[aria-label="..."]` for opening sources

When Google changes the UI, selectors in `scripts/*.py` need updating.
To re-inspect, launch a headed Playwright browser with the saved session
and explore interactively.

## Risk

This uses browser automation against a Google consumer product. The
risk is modest but non-zero:

- Google's abuse systems *could* flag the account. Unlikely at personal-
  scale usage, not impossible.
- The dedicated Chrome profile at `.chrome-profile/` holds your Google
  session. Keep it out of cloud-synced folders.
- `auth.json` holds the same session in a portable format. It's in
  `.gitignore` — never commit it.

If the account you log in with holds anything you can't afford to lose
access to (emails, Drive files, YouTube channel, linked "Sign in with
Google" services), consider using a dedicated Google account seeded with
only your notebooks.

## Project layout

```
.
├── auth.py                    # interactive login (you run this once)
├── install.py                 # cross-platform installer
├── scripts/
│   ├── _common.py             # shared: auth loading, error JSON, navigation
│   ├── list_notebooks.py
│   ├── list_sources.py
│   ├── create_notebook.py
│   ├── add_source.py
│   ├── query_notebook.py
│   └── get_source_content.py
├── skill/
│   └── SKILL.md.template      # installer fills in paths + writes to ~/.claude/skills/
├── README.md                  # you are here
├── LICENSE                    # MIT
└── .gitignore                 # excludes auth.json, .chrome-profile/, .venv/, etc.
```

`.venv/`, `auth.json`, `.chrome-profile/`, and `__pycache__/` are created
locally by the install + auth flow and never pushed.

## License

MIT. See [LICENSE](./LICENSE).

## Contributing

Issues and PRs welcome. Especially useful: selector fixes when Google
changes the NotebookLM UI, and locale variants beyond English/Turkish.
