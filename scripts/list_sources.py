"""List sources in a NotebookLM notebook.

Usage:
    python scripts/list_sources.py --notebook-id <uuid>

Output (stdout, JSON):
    [
      {"id": "<source-uuid>", "title": "...", "type": "markdown|pdf|web|..."},
      ...
    ]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import browser_context, die, goto_notebooklm, out_json

EXTRACT_JS = r"""
() => {
  const sources = [];
  const seen = new Set();
  const buttons = document.querySelectorAll('button[id^="source-item-more-button-"]');
  for (const b of buttons) {
    const m = b.id.match(/source-item-more-button-([a-f0-9-]+)/);
    if (!m) continue;
    const sourceId = m[1];
    if (seen.has(sourceId)) continue;
    seen.add(sourceId);

    // Walk up to the row that contains this button + the individual-source
    // checkbox (NOT the "select all" checkbox at the top of the panel).
    const isSelectAll = (el) =>
      /(Select all|Tüm kaynak)/i.test(el.getAttribute('aria-label') || '');
    let checkbox = null;
    let row = b;
    for (let i = 0; i < 8; i++) {
      if (!row.parentElement) break;
      row = row.parentElement;
      const cb = Array.from(row.querySelectorAll('input[type="checkbox"]'))
        .find(x => !isSelectAll(x));
      if (cb) { checkbox = cb; break; }
    }
    const title = checkbox ? (checkbox.getAttribute('aria-label') || '').trim() : '';
    const iconEl = row.querySelector('.source-item-source-icon');
    const iconText = iconEl ? (iconEl.innerText || '').trim() : '';
    sources.push({
      id: sourceId,
      title: title || '(untitled source)',
      type: iconText || null,
    });
  }
  return sources;
}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="List sources in a NotebookLM notebook.")
    parser.add_argument("--notebook-id", required=True, help="Notebook UUID.")
    args = parser.parse_args()

    with browser_context() as ctx:
        page = ctx.new_page()
        goto_notebooklm(page, f"/notebook/{args.notebook_id}")
        page.wait_for_timeout(2000)

        # If add-sources dialog is open (empty notebook), close it.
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

        try:
            sources = page.evaluate(EXTRACT_JS)
        except Exception as e:
            die("extract_failed", detail=str(e))

        out_json(sources)
    return 0


if __name__ == "__main__":
    sys.exit(main())
