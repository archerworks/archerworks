"""
chat_approval.py - chat approval (owner chat adapter) for ArcherWorks.

A drafted reply is posted to the owner's private chat and stored as pending.
Nothing is sent to a client until the owner replies in that chat:

  YES                 approve the newest pending draft (it is then ready to send by hand)
  NO                  reject and archive the newest pending draft
  EDIT <instructions> note changes for the newest pending draft
  NEXT                skip the newest pending draft and leave it for later
  STATUS              counts of pending, approved, rejected and skipped drafts

Only messages from the configured owner chat are accepted.

Mock mode (default) never calls the chat service: messages are written to
./outbox/chat_messages.log and replies are replayed from a sample file.
Live sending is not implemented in this demo; the adapter only needs
CHAT_BOT_TOKEN and CHAT_OWNER_CHAT_ID from the environment.

Standard library only. Python 3.9+.
"""

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTBOX = ROOT / "outbox"


def _now():
    return datetime.now(timezone.utc).isoformat()


class ChatApproval:
    def __init__(self, db_path=":memory:", mock=True):
        self.mock = mock
        self.owner_chat_id = os.environ.get("CHAT_OWNER_CHAT_ID", "")
        self.bot_token = os.environ.get("CHAT_BOT_TOKEN", "")
        self.conn = sqlite3.connect(db_path)
        self.conn.execute("""CREATE TABLE IF NOT EXISTS drafts (
            lead_id TEXT PRIMARY KEY, title TEXT, draft TEXT,
            status TEXT DEFAULT 'pending', edit_note TEXT,
            created_at TEXT, updated_at TEXT)""")
        self.conn.commit()
        self.sent = []

    # ---- outgoing -------------------------------------------------------
    def post_for_approval(self, lead_id, title, draft, score=None):
        """Queue a draft and post it to the owner's chat for a yes/no."""
        now = _now()
        self.conn.execute(
            "INSERT OR REPLACE INTO drafts (lead_id,title,draft,status,created_at,updated_at) VALUES (?,?,?,'pending',?,?)",
            (lead_id, title, draft, now, now))
        self.conn.commit()
        score_line = f"Score: {score}/100\n" if score is not None else ""
        text = (f"ArcherWorks - draft ready for approval\n{score_line}"
                f"{title}\n\n--------------------\n{draft}\n--------------------\n\n"
                f"Reply: YES / NO / EDIT [instructions] / NEXT")
        self._send(text)

    def _send(self, text):
        if self.mock or not self.bot_token or not self.owner_chat_id:
            OUTBOX.mkdir(exist_ok=True)
            with open(OUTBOX / "chat_messages.log", "a", encoding="utf-8") as f:
                f.write(f"[{_now()}] (mock, not sent)\n{text}\n\n")
            self.sent.append(text)
            return
        raise NotImplementedError("Live chat sending is not part of this demo; run in mock mode.")

    # ---- incoming -------------------------------------------------------
    def _newest_pending(self):
        cur = self.conn.execute(
            "SELECT lead_id, draft FROM drafts WHERE status='pending' ORDER BY created_at DESC, rowid DESC LIMIT 1")
        return cur.fetchone()

    def _set_status(self, lead_id, status, note=None):
        self.conn.execute("UPDATE drafts SET status=?, edit_note=COALESCE(?, edit_note), updated_at=? WHERE lead_id=?",
                          (status, note, _now(), lead_id))
        self.conn.commit()

    def handle_reply(self, chat_id, text) -> str:
        """Handle one owner reply. Returns the response text."""
        if not self.owner_chat_id or str(chat_id) != str(self.owner_chat_id):
            return "Ignored: message is not from the owner chat."
        text = (text or "").strip()
        cmd = text.upper().lstrip("/")

        if cmd == "YES":
            row = self._newest_pending()
            if not row:
                return "No pending drafts."
            self._set_status(row[0], "approved")
            return f"Approved. Draft ready to send:\n\n{row[1]}"

        if cmd == "NO":
            row = self._newest_pending()
            if not row:
                return "No pending drafts."
            self._set_status(row[0], "rejected")
            return "Rejected and archived."

        if cmd.startswith("EDIT"):
            row = self._newest_pending()
            if not row:
                return "No pending drafts to edit."
            note = text[4:].strip() or "(no instructions given)"
            self._set_status(row[0], "pending", note)
            return f"Noted edit for {row[0]}: {note}\nReply YES to approve the revised draft or NO to reject."

        if cmd == "NEXT":
            row = self._newest_pending()
            if not row:
                return "No pending drafts."
            self._set_status(row[0], "skipped")
            return "Skipped."

        if cmd == "STATUS":
            counts = dict(self.conn.execute("SELECT status, COUNT(*) FROM drafts GROUP BY status").fetchall())
            return " | ".join(f"{k}: {counts.get(k, 0)}" for k in ("pending", "approved", "rejected", "skipped"))

        return "Unknown command. Use YES, NO, EDIT [instructions], NEXT or STATUS."

    def status_of(self, lead_id):
        row = self.conn.execute("SELECT status FROM drafts WHERE lead_id=?", (lead_id,)).fetchone()
        return row[0] if row else None
