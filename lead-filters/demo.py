"""
demo.py - run the lead filters and the chat approval step on sample leads.

    python3 demo.py            # mock mode, offline

Prints what happened to each sample lead, then replays sample owner replies.
"""

import json
import os
from pathlib import Path

from lead_scoring import evaluate
from chat_approval import ChatApproval

ROOT = Path(__file__).resolve().parent


def main():
    leads = json.loads((ROOT / "samples" / "leads.json").read_text(encoding="utf-8"))
    replies = json.loads((ROOT / "samples" / "owner_replies.json").read_text(encoding="utf-8"))
    log = ROOT / "outbox" / "chat_messages.log"
    if log.exists():
        log.unlink()

    print("Mode: mock (offline, no chat service or API calls)\n")
    approval = ChatApproval(mock=True)
    seen = set()
    for lead in leads:
        r = evaluate(lead, seen_ids=seen)
        seen.add(lead.get("id"))
        score = "-" if r["score"] is None else f"{r['score']:>3}"
        print(f"[{r['status']:<10}] {score}  {r['title']}  ({r['reason']})")
        if r["status"] == "approval":
            approval.post_for_approval(r["id"], r["title"],
                                       f"Hi, thanks for posting about \"{r['title']}\". "
                                       "ArcherWorks can help with this. Could we talk about the details?",
                                       r["score"])

    print("\nOwner replies (sample):")
    owner = os.environ.get("CHAT_OWNER_CHAT_ID") or "sample-owner-chat"
    os.environ["CHAT_OWNER_CHAT_ID"] = owner
    approval.owner_chat_id = owner
    for reply in replies:
        response = approval.handle_reply(reply["chat_id"] if reply["chat_id"] != "owner" else owner, reply["text"])
        print(f"  <{reply['chat_id']}> {reply['text']}\n    -> {response.splitlines()[0]}")
    print("\nFinal status:", approval.handle_reply(owner, "STATUS"))
    print("Chat messages written to outbox/chat_messages.log (mock, nothing sent).")


if __name__ == "__main__":
    main()
