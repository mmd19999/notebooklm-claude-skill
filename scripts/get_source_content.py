"""Extract the text content of a source inside a NotebookLM notebook.

Opens the notebook, clicks the given source to open the source-viewer, then
extracts the stored/processed text (the same content NotebookLM uses to
answer questions — e.g. the scraped web-page body, the extracted PDF text,
the YouTube transcript, etc.).

Usage:
    python scripts/get_source_content.py \
        --notebook-id <uuid> --source-id <uuid> --output path/to/file.txt

Output (stdout, JSON):
    {"path": "path/to/file.txt", "chars": 12345, "title": "..."}

Notes:
  - Works for any source type NotebookLM has ingested. The exact formatting
    depends on the source (web pages include some navigation chrome; PDFs are
    cleaner).
  - If --output is omitted, the text goes to stdout with no JSON wrapper.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import browser_context, die, goto_notebooklm, out_json

# Find the source-stretched-button in the row that contains the more_vert
# button with our known source ID, and click it to open the source viewer.
CLICK_JS = r"""
(sourceId) => {
  const moreBtn = document.getElementById('source-item-more-button-' + sourceId);
  if (!moreBtn) return { ok: false, reason: 'source_not_found' };
  let row = moreBtn;
  for (let i = 0; i < 10; i++) {
    if (!row.parentElement) break;
    row = row.parentElement;
    if (row.querySelector('button.source-stretched-button')) break;
  }
  const btn = row.querySelector('button.source-stretched-button');
  if (!btn) return { ok: false, reason: 'stretched_button_not_found' };
  const title = btn.getAttribute('aria-label') || '';
  btn.click();
  return { ok: true, title };
}
"""

EXTRACT_JS = r"""
() => {
  const viewer = document.querySelector('source-viewer');
  if (!viewer) return { text: '', via: 'no_viewer' };

  // Prefer the structured doc-viewer (excludes viewer header/footer chrome).
  const doc = viewer.querySelector('labs-tailwind-doc-viewer') || viewer;
  const structured = Array.from(doc.querySelectorAll(
    'paragraph-element-view, heading-element-view, table-element-view, list-element-view'
  )).map(el => (el.innerText || '').trim()).filter(Boolean);

  if (structured.length) {
    return { text: structured.join('\n\n'), via: 'structured' };
  }

  // Fallback: full doc-viewer text (may include some chrome).
  return { text: (doc.innerText || '').trim(), via: 'doc_inner' };
}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract source text from a notebook.")
    parser.add_argument("--notebook-id", required=True)
    parser.add_argument("--source-id", required=True)
    parser.add_argument(
        "--output",
        default=None,
        help="Where to save the text. If omitted, prints text to stdout (no JSON wrapper).",
    )
    parser.add_argument("--wait", type=int, default=8, help="Seconds to wait for viewer to render.")
    args = parser.parse_args()

    with browser_context() as ctx:
        page = ctx.new_page()
        goto_notebooklm(page, f"/notebook/{args.notebook_id}")
        page.wait_for_timeout(2500)

        # Close add-sources dialog if open.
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

        result = page.evaluate(CLICK_JS, args.source_id)
        if not result.get("ok"):
            die("source_click_failed", reason=result.get("reason"))

        title = result.get("title", "")

        # Wait for viewer to hydrate. Poll until we see a source-viewer with
        # structured content or timeout.
        import time
        deadline = time.time() + args.wait + 4
        extracted = {"text": "", "via": "none"}
        while time.time() < deadline:
            page.wait_for_timeout(800)
            extracted = page.evaluate(EXTRACT_JS)
            if extracted["text"]:
                break

        if not extracted["text"]:
            die("source_content_empty", hint="Viewer rendered but no text was extracted.", via=extracted.get("via"))

        if args.output:
            out_path = Path(args.output).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(extracted["text"], encoding="utf-8")
            out_json({
                "path": str(out_path),
                "chars": len(extracted["text"]),
                "title": title,
                "via": extracted["via"],
            })
        else:
            # Plain text to stdout.
            sys.stdout.write(extracted["text"])
            sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
