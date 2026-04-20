"""Create a new NotebookLM notebook.

Usage:
    python scripts/create_notebook.py --title "My research notebook"

Output (stdout, JSON):
    {"id": "<uuid>", "title": "<title>", "url": "https://..."}
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import NOTEBOOKLM_BASE, browser_context, die, goto_notebooklm, out_json


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a new NotebookLM notebook.")
    parser.add_argument("--title", required=True, help="Title for the new notebook.")
    args = parser.parse_args()

    with browser_context() as ctx:
        page = ctx.new_page()
        goto_notebooklm(page, "/")

        # EN: "Create new notebook", TR: "Not defteri oluştur"
        try:
            page.locator(
                "button[aria-label='Create new notebook'], "
                "button[aria-label='Not defteri oluştur']"
            ).first.click(timeout=15000)
        except Exception:
            try:
                page.get_by_role("button", name=re.compile(r"(Create new|Create notebook|Not defteri oluştur)", re.I)).first.click(timeout=10000)
            except Exception as e:
                die("create_button_not_found", hint="NotebookLM UI may have changed.", detail=str(e))

        # Wait for the URL to change to /notebook/<full-uuid>.
        uuid_re = r"/notebook/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}"
        try:
            page.wait_for_url(re.compile(uuid_re), timeout=30000)
        except Exception as e:
            die("notebook_not_opened", hint="Creation click did not navigate to a new notebook.", detail=str(e), current_url=page.url)

        # Let the URL fully settle, then capture.
        page.wait_for_timeout(1000)
        m = re.search(r"/notebook/([a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})", page.url)
        if not m:
            die("notebook_id_not_found", url=page.url)
        nb_id = m.group(1)

        # Close the add-source dialog if it auto-opened. EN: "Close", TR: "Kapat".
        page.wait_for_timeout(1500)
        try:
            close_btn = page.locator(
                "add-sources-dialog button[aria-label='Close'], "
                "add-sources-dialog button[aria-label='Kapat']"
            ).first
            if close_btn.is_visible(timeout=1500):
                close_btn.click()
                page.wait_for_timeout(500)
        except Exception:
            pass

        # Set the title by clicking the editable title and typing.
        try:
            title_input = page.locator("editable-project-title input.title-input").first
            title_input.click(timeout=5000)
            # Select all + overwrite
            title_input.press("Meta+A")
            title_input.fill(args.title)
            title_input.press("Enter")
            page.wait_for_timeout(800)
        except Exception as e:
            # Creation worked; just title-rename failed. Report a soft warn.
            print(
                '{"warning": "title_set_failed", "detail": "%s"}' % str(e).replace('"', "'"),
                file=sys.stderr,
            )

        out_json({
            "id": nb_id,
            "title": args.title,
            "url": f"{NOTEBOOKLM_BASE}/notebook/{nb_id}",
        })
    return 0


if __name__ == "__main__":
    sys.exit(main())
