#!/usr/bin/env python3
"""ArcherWorks WhatsApp qualifier bot demo.

A webhook handler shaped for the WhatsApp Business Cloud API:
  * GET  /webhook  - endpoint verification (hub.mode, hub.verify_token, hub.challenge)
  * POST /webhook  - incoming message notifications

It runs a short English/Spanish qualifying conversation (name, need, location,
timing) and builds a structured lead. The sender's WhatsApp number is used as
the contact.

Mock mode (default) replays sample webhook payloads offline and writes the
outgoing reply payloads to ./outbox/ instead of calling the API.
Server mode starts a local HTTP server so you can point a test setup at it.

Standard library only; Python 3.9+.
"""
import argparse
import hashlib
import hmac
import json
import os
import re
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
OUTBOX = ROOT / "outbox"


def load_env(path=ROOT / ".env"):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env()

VERIFY_TOKEN = os.environ.get("WHATSAPP_VERIFY_TOKEN", "your_verify_token_here")
APP_SECRET = os.environ.get("WHATSAPP_APP_SECRET", "")
BUSINESS = os.environ.get("BUSINESS_NAME", "Sample Home Services (demo business)")

T = {
    "en": {
        "greeting": "Hi! Thanks for messaging {biz}. I'm an automated assistant. I can take a few details so the owner can follow up.",
        "name": "Great. What's your name?",
        "need": "Thanks, {name}. What do you need help with?",
        "location": "Which town or area is the job in?",
        "timing": "When do you need it done? (today, this week, or just planning)",
        "done_ready": "Thank you, {name}. I've sent your request to the owner, who will reply here. Reply STOP to opt out of messages.",
        "done_later": "Thank you, {name}. I've noted your request for the owner. Reply STOP to opt out of messages.",
        "after": "Your details are already with the owner. They will reply here.",
        "human": "No problem. I'll ask the owner to reply to you personally.",
        "stop": "You're opted out and won't receive more messages from this assistant.",
    },
    "es": {
        "greeting": "",
        "name": "Perfecto. ¿Cuál es su nombre?",
        "need": "Gracias, {name}. ¿Qué necesita?",
        "location": "¿En qué ciudad o zona está el trabajo?",
        "timing": "¿Para cuándo lo necesita? (hoy, esta semana o solo está planeando)",
        "done_ready": "Gracias, {name}. Envié su solicitud al dueño, quien le responderá por aquí. Responda STOP para no recibir más mensajes.",
        "done_later": "Gracias, {name}. Anoté su solicitud para el dueño. Responda STOP para no recibir más mensajes.",
        "after": "Sus datos ya están con el dueño. Le responderá por aquí.",
        "human": "Con gusto. Le pediré al dueño que le responda personalmente.",
        "stop": "Ha cancelado los mensajes y no recibirá más mensajes de este asistente.",
    },
}
GREETING_ES = "¡Hola! Gracias por escribir a {biz}. Soy un asistente automatizado. Puedo tomar algunos datos para que el dueño le responda."
LANG_PROMPT = "What language do you prefer? Reply 1 for English or 2 para español. / ¿Qué idioma prefiere? Responda 1 for English o 2 para español."
OPENERS = r"^\W*(hi|hello|hey|hola|buenas(\s+(tardes|noches|d[ií]as))?)\W*"


def extract_need(text):
    """If the opening message describes a problem, keep it as the need."""
    rest = re.sub(OPENERS, "", text.strip(), flags=re.I).strip(" ,.!")
    if len(rest.split()) >= 3 and not re.search(r"\b(help|ayuda)\b\s*$", rest, re.I):
        return rest[0].upper() + rest[1:]
    return None

STEPS = ("name", "need", "location", "timing")
TIMING = [
    ("urgent", r"\b(emergency|urgent|asap|right now|today|tonight|now|emergencia|urgente|ya|ahora|hoy|esta noche)\b"),
    ("this_week", r"\b(this week|tomorrow|soon|few days|esta semana|mañana|pronto)\b"),
    ("planning", r"\b(planning|later|next month|next year|no rush|quote|planeando|planificando|más adelante|proximo mes|próximo mes|sin prisa|cotización)\b"),
]
SESSIONS = {}  # in-memory per sender; use a database in a real deployment


def classify_timing(text):
    for label, pattern in TIMING:
        if re.search(pattern, text, re.I):
            return label
    return "unspecified"


def choose_language(text):
    low = text.strip().lower()
    if low in ("2", "es", "español", "espanol") or re.search(r"\b(hola|español|espanol|buenas|necesito)\b", low):
        return "es"
    if low in ("1", "en", "english", "inglés", "ingles") or re.search(r"\b(hi|hello|english)\b", low):
        return "en"
    return None


class Session:
    def __init__(self, sender):
        self.sender = sender
        self.language = None
        self.step = "language"
        self.lead = {"name": None, "need": None, "location": None, "timing": None, "timing_text": None}
        self.flags = []
        self.opted_out = False

    def t(self, key, **kw):
        return T[self.language or "en"][key].format(biz=BUSINESS, **kw)

    def handle(self, text):
        text = (text or "").strip()
        if self.opted_out:
            return None
        if text.lower() in ("stop", "unsubscribe", "baja", "cancelar"):
            self.opted_out = True
            return self.t("stop")
        if self.step == "language":
            self.opening_need = extract_need(text)
            lang = choose_language(text)
            if lang is None:
                self.step = "language_choice"
                return (T["en"]["greeting"].format(biz=BUSINESS) + "\n\n"
                        + GREETING_ES.format(biz=BUSINESS) + "\n\n" + LANG_PROMPT)
            self.language = lang
            return self.start_questions()
        if self.step == "language_choice":
            self.language = choose_language(text) or "en"
            return self.start_questions()
        if re.search(r"\b(human|person|persona|humano|representante)\b", text, re.I) and self.step != "name":
            if "Escalated: asked for a person" not in self.flags:
                self.flags.append("Escalated: asked for a person")
            if self.step == "done":
                return self.t("human")
        if self.step == "done":
            return self.t("after")
        if self.step == "timing":
            self.lead["timing_text"] = text
            self.lead["timing"] = classify_timing(text)
        else:
            self.lead[self.step] = text
        # Move to the next question that is still unanswered (the opening
        # message may already have described the need).
        for nxt in STEPS[STEPS.index(self.step) + 1:]:
            if not self.lead[nxt]:
                self.step = nxt
                return self.t(self.step, name=self.lead["name"] or "")
        self.step = "done"
        return self.t("done_ready" if self.record()["job_ready"] else "done_later", name=self.lead["name"])

    def start_questions(self):
        need = getattr(self, "opening_need", None)
        if need:
            self.lead["need"] = need
        self.step = "name"
        return self.t("name")

    def record(self):
        l = self.lead
        complete = all(l[f] for f in STEPS)
        ready = bool(complete and l["timing"] in ("urgent", "this_week") and not self.flags)
        return {
            "lead_id": "wa-" + hashlib.sha1(self.sender.encode()).hexdigest()[:8],
            "source": "whatsapp",
            "language": self.language or "en",
            "status": "qualified_job_ready" if ready else ("incomplete" if not complete else "qualified_not_ready"),
            "job_ready": ready,
            "name": l["name"],
            "need": l["need"],
            "location": l["location"],
            "timing": l["timing"],
            "timing_text": l["timing_text"],
            "contact": "+" + self.sender if not self.sender.startswith("+") else self.sender,
            "flags": self.flags,
            "opted_out": self.opted_out,
            "demo_note": "Fictional sample data from an ArcherWorks demo example.",
        }


# ---------------------------------------------------------------- webhook API

def verify_webhook(query):
    """GET verification. Returns (status, body)."""
    mode = query.get("hub.mode", [""])[0]
    token = query.get("hub.verify_token", [""])[0]
    challenge = query.get("hub.challenge", [""])[0]
    if mode == "subscribe" and hmac.compare_digest(token, VERIFY_TOKEN):
        return 200, challenge
    return 403, "Verification failed"


def valid_signature(raw_body, header):
    """Check X-Hub-Signature-256 when an app secret is configured."""
    if not APP_SECRET or "your_" in APP_SECRET:
        return True
    expected = "sha256=" + hmac.new(APP_SECRET.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header or "", expected)


def reply_payload(to, body):
    """Outgoing text message in the Cloud API send format."""
    return {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to,
            "type": "text", "text": {"preview_url": False, "body": body}}


def handle_notification(payload):
    """Process an incoming Cloud API webhook notification.
    Returns a list of outgoing reply payloads (one per incoming text message)."""
    replies = []
    if payload.get("object") != "whatsapp_business_account":
        return replies
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            # Status updates (sent/delivered/read) carry no message; ignore them.
            for msg in value.get("messages", []) or []:
                sender = msg.get("from", "")
                if msg.get("type") != "text":
                    session = SESSIONS.setdefault(sender, Session(sender))
                    replies.append(reply_payload(sender, "Please send your message as text. / Por favor envíe su mensaje como texto."))
                    continue
                text = msg.get("text", {}).get("body", "")
                session = SESSIONS.setdefault(sender, Session(sender))
                answer = session.handle(text)
                if answer:
                    replies.append(reply_payload(sender, answer))
    return replies


# ---------------------------------------------------------------- mock runner

def inbound(sender, text, msg_type="text"):
    message = {"from": sender, "id": "wamid.DEMO" + hashlib.md5((sender + text).encode()).hexdigest()[:10],
               "timestamp": str(int(datetime.now(timezone.utc).timestamp())), "type": msg_type}
    if msg_type == "text":
        message["text"] = {"body": text}
    return {"object": "whatsapp_business_account", "entry": [{"id": "DEMO_WABA_ID", "changes": [{
        "field": "messages", "value": {
            "messaging_product": "whatsapp",
            "metadata": {"display_phone_number": "15550000000", "phone_number_id": "DEMO_PHONE_NUMBER_ID"},
            "contacts": [{"profile": {"name": "Sample Sender"}, "wa_id": sender}],
            "messages": [message]}}]}]}


def run_mock():
    OUTBOX.mkdir(exist_ok=True)
    for old in OUTBOX.glob("*.json"):
        old.unlink()
    print("Mode: mock (offline, no API calls)\n")

    status, body = verify_webhook({"hub.mode": ["subscribe"], "hub.verify_token": [VERIFY_TOKEN],
                                   "hub.challenge": ["1158201444"]})
    print(f"GET /webhook verification with the configured token -> {status}, challenge echoed: {body == '1158201444'}")
    status, _ = verify_webhook({"hub.mode": ["subscribe"], "hub.verify_token": ["wrong"], "hub.challenge": ["x"]})
    print(f"GET /webhook verification with a wrong token -> {status}\n")

    leads = []
    n = 0
    for sample in sorted((ROOT / "samples").glob("conversation_*.json")):
        data = json.loads(sample.read_text(encoding="utf-8"))
        sender = data["from"]
        print(f"=== {sample.name}: {data['description']} ===")
        for text in data["messages"]:
            notification = inbound(sender, text)
            replies = handle_notification(notification)
            print(f"  <- webhook message from {sender}: {text}")
            for r in replies:
                n += 1
                (OUTBOX / f"reply_{n:02d}.json").write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8")
                print(f"  -> reply payload: {r['text']['body']}")
        lead = SESSIONS[sender].record()
        leads.append(lead)
        print("  Lead record:")
        print("  " + json.dumps(lead, indent=2, ensure_ascii=False).replace("\n", "\n  ") + "\n")
    (OUTBOX / "leads.json").write_text(json.dumps(leads, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {n} outgoing reply payloads and {len(leads)} lead records to ./outbox/")


# ---------------------------------------------------------------- HTTP server

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path != "/webhook":
            return self._send(404, "Not found")
        status, body = verify_webhook(parse_qs(url.query))
        self._send(status, body)

    def do_POST(self):
        if urlparse(self.path).path != "/webhook":
            return self._send(404, "Not found")
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if not valid_signature(raw, self.headers.get("X-Hub-Signature-256")):
            return self._send(403, "Invalid signature")
        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return self._send(400, "Invalid JSON")
        replies = handle_notification(payload)
        # Replies are prepared here. Sending them requires a call to the Cloud API
        # with an access token, which this demo does not make. In mock/server mode
        # they are written to ./outbox/ and returned in the HTTP response.
        OUTBOX.mkdir(exist_ok=True)
        with (OUTBOX / "server_replies.jsonl").open("a", encoding="utf-8") as fh:
            for r in replies:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        self._send(200, json.dumps({"received": True, "replies": replies}, ensure_ascii=False), "application/json")

    def _send(self, status, body, ctype="text/plain"):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    p = argparse.ArgumentParser(description="ArcherWorks WhatsApp qualifier bot demo")
    p.add_argument("--mock", action="store_true", help="replay sample webhook payloads offline (default)")
    p.add_argument("--serve", action="store_true", help="run a local webhook server")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    args = p.parse_args()
    if args.serve:
        print(f"Webhook server on http://localhost:{args.port}/webhook (replies are saved to ./outbox, not sent)")
        HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
    else:
        run_mock()


if __name__ == "__main__":
    sys.exit(main())
