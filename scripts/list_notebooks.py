"""List NotebookLM notebooks.

Usage:
    python scripts/list_notebooks.py
    python scripts/list_notebooks.py --all           # include featured/public
    python scripts/list_notebooks.py --owned-only    # (default) hide featured
    python scripts/list_notebooks.py --match "regex" # filter by title

Output: JSON array on stdout, one object per notebook:
    {
      "id": "<uuid>",
      "title": "...",
      "source_count": 12,
      "last_modified_text": "20 Jan 2026",
      "is_public": false,
      "url": "https://notebooklm.google.com/notebook/<uuid>"
    }
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import NOTEBOOKLM_BASE, browser_context, goto_notebooklm, out_json

EXTRACT_JS = r"""
() => {
  const cards = [];
  const seen = new Set();
  // Find card containers. The bare <a href="/notebook/..."> often has
  // empty innerText because the title/date live in sibling elements, so we
  // walk up to the nearest ancestor with substantive text.
  const anchors = Array.from(document.querySelectorAll('a[href^="/notebook/"]'));
  for (const a of anchors) {
    const href = a.getAttribute('href') || '';
    const m = href.match(/\/notebook\/([a-f0-9-]+)/);
    if (!m) continue;
    const id = m[1];
    if (seen.has(id)) continue;
    seen.add(id);

    // Walk up to find the card container with actual content.
    let container = a;
    for (let i = 0; i < 6 && container && container.parentElement; i++) {
      const t = (container.innerText || '').trim();
      if (t.split('\n').filter(Boolean).length >= 2) break;
      container = container.parentElement;
    }
    const rawText = (container.innerText || '').trim();
    const lines = rawText.split('\n').map(s => s.trim()).filter(Boolean);

    // The metadata line looks like "20 Jan 2026·12 sources" or Turkish equivalent.
    let dateLine = '', sourceCount = null;
    for (let i = lines.length - 1; i >= 0; i--) {
      if (lines[i].includes('·')) {
        dateLine = lines[i];
        const [_, num] = lines[i].match(/(\d+)\s*\S+\s*$/) || [];
        if (num) sourceCount = parseInt(num, 10);
        lines.splice(i, 1);
        break;
      }
    }

    const isPublic = lines.some(l => l.toLowerCase() === 'public');
    // Strip known non-title tokens.
    const titleLines = lines.filter(l =>
      !/^(public|more_vert|settings|add)$/i.test(l)
    );
    // Drop a leading emoji-only line if present.
    if (titleLines.length > 1 && /^[\p{Emoji}\p{Emoji_Presentation}\p{Emoji_Modifier}\s]+$/u.test(titleLines[0])) {
      titleLines.shift();
    }
    const title = titleLines.join(' ').trim() || '(untitled)';
    const lastModified = dateLine.split('·')[0].trim();

    cards.push({
      id,
      title,
      source_count: sourceCount,
      last_modified_text: lastModified,
      is_public: isPublic,
    });
  }
  return cards;
}
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="List notebooks from your NotebookLM account.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Include featured/public notebooks (default: only your own).",
    )
    parser.add_argument(
        "--match",
        default=None,
        help="Case-insensitive regex on title to filter results.",
    )
    args = parser.parse_args()

    with browser_context() as ctx:
        page = ctx.new_page()
        goto_notebooklm(page, "/")

        # Scroll a bit in case the list virtualizes at the bottom.
        page.mouse.wheel(0, 2000)
        page.wait_for_timeout(700)
        page.mouse.wheel(0, 4000)
        page.wait_for_timeout(700)

        notebooks = page.evaluate(EXTRACT_JS)

    if not args.all:
        notebooks = [n for n in notebooks if not n.get("is_public")]
    if args.match:
        pat = re.compile(args.match, re.IGNORECASE)
        notebooks = [n for n in notebooks if pat.search(n["title"])]

    for n in notebooks:
        n["url"] = f"{NOTEBOOKLM_BASE}/notebook/{n['id']}"

    out_json(notebooks)
    return 0


if __name__ == "__main__":
    sys.exit(main())
