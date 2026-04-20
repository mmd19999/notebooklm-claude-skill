"""Ask a question in a NotebookLM notebook's chat.

Usage:
    python scripts/query_notebook.py --notebook-id <uuid> --question "What does this cover?"

Output (stdout, JSON):
    {
      "question": "...",
      "answer": "...",        # plain text, concatenated paragraphs
      "citations": [          # source IDs the answer references (best effort)
        {"marker": "1", "source_id": "..."},
        ...
      ]
    }

Notes:
  - Waits up to --timeout seconds (default 180) for the response to complete.
  - Response detection: polls .individual-message count; when a new message
    stops growing for a few ticks, treat it as complete.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import browser_context, die, goto_notebooklm, out_json

# Count messages + extract the assistant's clean answer from the last one.
# The answer body lives in <paragraph-element-view> inside the chat message.
# We explicitly exclude chat-actions, follow-up, and mat-card-actions.
SNAPSHOT_JS = r"""
() => {
  const msgs = Array.from(document.querySelectorAll('chat-message .individual-message, chat-message.individual-message'));
  const last = msgs[msgs.length - 1];
  if (!last) return { count: 0, answer: '', raw: '' };

  // Prefer paragraph-element-view (the actual answer body).
  const paragraphs = Array.from(last.querySelectorAll('paragraph-element-view'))
    .map(p => (p.innerText || '').trim())
    .filter(Boolean);

  let answer;
  if (paragraphs.length) {
    answer = paragraphs.join('\n\n');
  } else {
    // Fallback: grab mat-card-content minus actions/follow-up noise.
    const card = last.querySelector('mat-card-content') || last;
    const clone = card.cloneNode(true);
    clone.querySelectorAll('mat-card-actions, chat-actions, follow-up').forEach(n => n.remove());
    answer = (clone.innerText || '').trim();
  }

  const raw = (last.innerText || '').trim();
  return { count: msgs.length, answer, raw };
}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Ask a question in a notebook chat.")
    parser.add_argument("--notebook-id", required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--timeout", type=int, default=180, help="Max seconds to wait for a complete answer.")
    args = parser.parse_args()

    with browser_context() as ctx:
        page = ctx.new_page()
        goto_notebooklm(page, f"/notebook/{args.notebook_id}")
        page.wait_for_timeout(3000)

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

        # Find the chat textarea. EN: "Query box", TR: "Sorgu kutusu".
        chat = page.locator(
            "textarea[aria-label='Query box'], "
            "textarea[aria-label='Sorgu kutusu'], "
            "textarea.query-box-input"
        ).first
        try:
            chat.wait_for(state="visible", timeout=10000)
            chat.click()
            chat.fill(args.question)
        except Exception as e:
            die("chat_input_not_found", detail=str(e))

        # Count messages before sending, so we can detect the new ones.
        before = page.evaluate(SNAPSHOT_JS)
        before_count = before["count"]

        # Send. EN: "Send", TR: "Gönder". Multiple send buttons exist (source-
        # discovery has one too), so scope to the chat-panel.
        try:
            send_btn = page.locator(
                "chat-panel button[aria-label='Send'], "
                "chat-panel button[aria-label='Gönder']"
            ).first
            send_btn.click(timeout=5000)
        except Exception:
            # Fallback: press Enter inside the textarea
            try:
                chat.press("Enter")
            except Exception as e:
                die("send_failed", detail=str(e))

        # Wait for a NEW message to appear, then wait for it to stop growing.
        deadline = time.time() + args.timeout
        new_seen = False
        last_len = -1
        stable_ticks = 0
        final = None
        while time.time() < deadline:
            page.wait_for_timeout(1500)
            snap = page.evaluate(SNAPSHOT_JS)
            count = snap["count"]
            if count > before_count + 1:
                new_seen = True
            if new_seen:
                cur_len = len(snap["answer"])
                if cur_len == last_len:
                    stable_ticks += 1
                else:
                    stable_ticks = 0
                    last_len = cur_len
                if stable_ticks >= 3 and cur_len > 0:
                    final = snap
                    break
        if not final:
            die(
                "answer_timeout",
                hint="Assistant response did not stabilise in time.",
                timeout=args.timeout,
            )

        # Normalise inline citation markers. NotebookLM renders them as
        # standalone lines of digits between paragraph text, which show up
        # as "...word\n1\n2\n3\nnext word". We collapse runs to "[1][2][3]".
        answer_text = final["answer"]
        run_re = re.compile(r"\n(\d{1,3}(?:\n\d{1,3})*)\n")
        all_markers: list[str] = []

        def _replace(m: re.Match) -> str:
            nums = m.group(1).split("\n")
            all_markers.extend(nums)
            return " " + "".join(f"[{n}]" for n in nums)

        answer_text = run_re.sub(_replace, answer_text)
        answer_text = re.sub(r" +", " ", answer_text).strip()

        seen = set()
        citations = []
        for m in all_markers:
            if m in seen:
                continue
            seen.add(m)
            citations.append({"marker": m, "source_id": None})

        out_json({
            "question": args.question,
            "answer": answer_text,
            "citations": citations,
        })
    return 0


if __name__ == "__main__":
    sys.exit(main())
