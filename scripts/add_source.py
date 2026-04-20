"""Add a URL as a source to a NotebookLM notebook.

Usage:
    python scripts/add_source.py --notebook-id <uuid> --url https://example.com/article

Output (stdout, JSON):
    {"source_id": "<uuid>", "title": "...", "status": "added"}

Notes:
  - Only URLs are supported in this script (web pages + YouTube).
  - For PDFs/audio/Drive, use the UI or a dedicated upload script (TODO).
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import browser_context, die, goto_notebooklm, out_json

LIST_JS = r"""
() => {
  const out = [];
  const isSelectAll = (el) =>
    /(Select all|Tüm kaynak)/i.test(el.getAttribute('aria-label') || '');
  document.querySelectorAll('button[id^="source-item-more-button-"]').forEach(b => {
    const m = b.id.match(/source-item-more-button-([a-f0-9-]+)/);
    if (!m) return;
    let row = b, cb = null;
    for (let i = 0; i < 8; i++) {
      if (!row.parentElement) break;
      row = row.parentElement;
      const found = Array.from(row.querySelectorAll('input[type="checkbox"]'))
        .find(x => !isSelectAll(x));
      if (found) { cb = found; break; }
    }
    const title = cb ? (cb.getAttribute('aria-label') || '').trim() : '';
    out.push({id: m[1], title});
  });
  return out;
}
"""


def get_source_set(page) -> dict[str, str]:
    rows = page.evaluate(LIST_JS)
    return {r["id"]: r["title"] for r in rows}


def main() -> int:
    parser = argparse.ArgumentParser(description="Add a URL source to a notebook.")
    parser.add_argument("--notebook-id", required=True)
    parser.add_argument("--url", required=True, help="The URL to add (web page or YouTube).")
    parser.add_argument("--timeout", type=int, default=120, help="Seconds to wait for source ingestion.")
    args = parser.parse_args()

    with browser_context(headless=True) as ctx:
        page = ctx.new_page()
        goto_notebooklm(page, f"/notebook/{args.notebook_id}")
        page.wait_for_timeout(2500)

        before = get_source_set(page)

        # If add-sources dialog is NOT already open (non-empty notebook),
        # click the Add source button. EN: "Add source", TR: "Kaynak ekle".
        dialog = page.locator("add-sources-dialog").first
        try:
            if not dialog.is_visible(timeout=1500):
                page.locator(
                    "button[aria-label='Add source'], "
                    "button[aria-label='Add sources'], "
                    "button[aria-label='Kaynak ekle']"
                ).first.click(timeout=10000)
                page.wait_for_timeout(1000)
        except Exception:
            # Might already be visible; continue.
            pass

        # Click the Websites option. EN: "Website", TR: "Web siteleri".
        try:
            page.get_by_role("button", name=re.compile(r"(Websites?|Web siteleri)", re.I)).first.click(timeout=10000)
        except Exception as e:
            die("websites_option_not_found", hint="Add-sources dialog layout may have changed.", detail=str(e))

        page.wait_for_timeout(1000)

        # Fill the URL textarea. EN: aria "Paste URLs"/"Enter URLs", TR: "URL'leri girin".
        try:
            url_textarea = page.locator(
                "textarea[aria-label*='URL'], "
                "textarea[aria-label*=\"URL'\"], "
                "textarea[placeholder*='Paste'], "
                "textarea[placeholder*='Bağlantıları']"
            ).first
            url_textarea.fill(args.url, timeout=10000)
        except Exception as e:
            die("url_input_not_found", detail=str(e))

        page.wait_for_timeout(500)

        # Click the submit button. EN: "Insert"/"Add", TR: "Ekle".
        # Scope to the dialog to avoid clicking the homepage "Add source" button.
        clicked = False
        for name_re in [r"^Insert$", r"^Add$", r"^Ekle$"]:
            try:
                btn = page.locator("add-sources-dialog, [role='dialog']").locator("button", has_text=re.compile(name_re, re.I)).first
                if btn.is_visible(timeout=1000):
                    btn.click()
                    clicked = True
                    break
            except Exception:
                continue
        if not clicked:
            # Last resort: press Enter inside the textarea (works for some forms).
            try:
                url_textarea.press("Control+Enter")
                clicked = True
            except Exception:
                pass
        if not clicked:
            die("submit_button_not_found", hint="Could not find the Insert/Add button in the dialog.")

        # Wait for the source to appear.
        deadline = time.time() + args.timeout
        new_id, new_title = None, None
        while time.time() < deadline:
            page.wait_for_timeout(1500)
            after = get_source_set(page)
            diff = {k: v for k, v in after.items() if k not in before}
            if diff:
                new_id, new_title = next(iter(diff.items()))
                # Make sure it's no longer in "Processing" state by re-checking briefly.
                page.wait_for_timeout(800)
                break
        if not new_id:
            die("source_not_detected", hint="Source ingestion may still be in progress.", timeout=args.timeout)

        out_json({
            "source_id": new_id,
            "title": new_title,
            "status": "added",
        })
    return 0


if __name__ == "__main__":
    sys.exit(main())
