#!/usr/bin/env python3
"""ArcherWorks voice receptionist integration demo.

A provider-agnostic webhook example for an AI voice receptionist. Voice AI
platforms (Retell is one example) can call a custom webhook or tool during a
call; this handler shows the logic such an endpoint would run.

Consent rule enforced in code:
  * The greeting discloses that the call may be recorded and transcribed and
    asks the caller for consent.
  * Nothing from the call is recorded, transcribed, stored or summarized until
    the caller says yes.
  * If the caller says no (or never clearly says yes), no transcript is kept and
    no lead is built from the call. The caller is offered a message line or
    office hours instead.

Mock mode (default) replays sample call events offline.
Server mode runs a local HTTP endpoint at POST /voice/events.

Standard library only; Python 3.9+.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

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

BUSINESS = os.environ.get("BUSINESS_NAME", "Sample Home Services (demo business)")
OFFICE_HOURS = {"en": "Monday to Friday, 8 AM to 5 PM", "es": "lunes a viernes, de 8 AM a 5 PM"}

GREETING = {
    "en": ("Hello, thank you for calling {biz}. I'm an automated assistant. "
           "This call may be recorded and transcribed so the owner can follow up on your request. "
           "Do you agree to this call being recorded and transcribed? Please say yes or no."),
    "es": ("Hola, gracias por llamar a {biz}. Soy un asistente automatizado. "
           "Esta llamada puede ser grabada y transcrita para que el dueño pueda dar seguimiento a su solicitud. "
           "¿Está de acuerdo con que esta llamada sea grabada y transcrita? Por favor diga sí o no."),
}

SAY = {
    "en": {
        "unclear": "Sorry, I didn't catch that. Do you agree to this call being recorded and transcribed? Please say yes or no.",
        "declined": ("Understood. This call will not be recorded or transcribed. "
                     "You can reach the office during office hours, {hours}, or use the contact form on our website. Goodbye."),
        "declined_again": "This call is not being recorded or transcribed. Goodbye.",
        "thanks": "Thank you. ",
        "name": "What's your name?",
        "need": "Thanks, {name}. What can we help you with?",
        "location": "Which town or area is that in?",
        "timing": "When do you need it done?",
        "contact": "What's the best phone number to call you back?",
        "done": "Thank you, {name}. I've passed your details to the owner, who will follow up. Goodbye.",
        "done_later": "Thank you, {name}. I've noted your request for the owner. Goodbye.",
    },
    "es": {
        "unclear": "Disculpe, no le entendí. ¿Está de acuerdo con que esta llamada sea grabada y transcrita? Por favor diga sí o no.",
        "declined": ("Entendido. Esta llamada no será grabada ni transcrita. "
                     "Puede comunicarse con la oficina en horario de {hours}, o usar el formulario de contacto en nuestro sitio web. Adiós."),
        "declined_again": "Esta llamada no está siendo grabada ni transcrita. Adiós.",
        "thanks": "Gracias. ",
        "name": "¿Cuál es su nombre?",
        "need": "Gracias, {name}. ¿En qué podemos ayudarle?",
        "location": "¿En qué ciudad o zona es?",
        "timing": "¿Para cuándo lo necesita?",
        "contact": "¿Cuál es el mejor número para devolverle la llamada?",
        "done": "Gracias, {name}. Pasé sus datos al dueño, quien le contactará. Adiós.",
        "done_later": "Gracias, {name}. Anoté su solicitud para el dueño. Adiós.",
    },
}

STEPS = ("name", "need", "location", "timing", "contact")
YES = r"^\W*(yes|yeah|yep|sure|ok|okay|i agree|agreed|that's fine|fine|sí|si|claro|de acuerdo|está bien|esta bien)\b"
NO = r"^\W*(no|nope|nah|don't|do not|i don't|i do not|no thanks|no gracias|prefiero que no)\b"
SPANISH = r"\b(hola|buenas|español|espanol|necesito|quiero)\b"
TIMING = [
    ("urgent", r"\b(emergency|urgent|asap|right now|today|tonight|now|as soon as possible|emergencia|urgente|ya|ahora|hoy|lo antes posible)\b"),
    ("this_week", r"\b(this week|tomorrow|soon|esta semana|mañana|pronto)\b"),
    ("planning", r"\b(planning|later|next month|no rush|quote|planeando|más adelante|sin prisa|cotización)\b"),
]
CALLS = {}


def classify_timing(text):
    for label, pattern in TIMING:
        if re.search(pattern, text or "", re.I):
            return label
    return "unspecified"


class Call:
    """Consent states: pending -> consented | declined."""

    def __init__(self, call_id, language="en", caller_number=None):
        self.call_id = call_id
        self.language = language if language in ("en", "es") else "en"
        self.caller_number = caller_number
        self.consent = "pending"
        self.consent_prompts = 0
        self.step = "name"
        self.answers = {k: None for k in STEPS}
        self.transcript = []  # only filled after consent
        self.ended = False

    def say(self, key, **kw):
        return SAY[self.language][key].format(biz=BUSINESS, hours=OFFICE_HOURS[self.language],
                                              name=self.answers["name"] or "", **kw)

    # -- events ------------------------------------------------------------
    def start(self):
        self.consent_prompts = 1
        return {"say": GREETING[self.language].format(biz=BUSINESS),
                "recording_allowed": False, "transcription_allowed": False}

    def utterance(self, text):
        text = (text or "").strip()
        if self.ended:
            return {"say": None, "recording_allowed": False, "transcription_allowed": False}

        if self.consent == "declined":
            # A "no" is respected for the rest of the call: nothing is stored.
            return {"say": self.say("declined_again"), "recording_allowed": False,
                    "transcription_allowed": False, "end_call": True}

        if self.consent == "pending":
            if re.search(SPANISH, text, re.I) and self.language != "es":
                self.language = "es"
            if re.search(NO, text, re.I):
                self.consent = "declined"
                self.transcript.clear()
                return {"say": self.say("declined"), "recording_allowed": False,
                        "transcription_allowed": False, "end_call": True,
                        "action_for_provider": "stop_recording_and_discard_any_buffered_audio"}
            if re.search(YES, text, re.I):
                self.consent = "consented"
                # Transcription starts only now, after consent.
                self.transcript.append({"speaker": "caller", "text": text})
                return {"say": self.say("thanks") + self.say("name"), "recording_allowed": True,
                        "transcription_allowed": True}
            self.consent_prompts += 1
            if self.consent_prompts > 2:
                # No clear yes after a second prompt: treat as no consent.
                self.consent = "declined"
                return {"say": self.say("declined"), "recording_allowed": False,
                        "transcription_allowed": False, "end_call": True,
                        "action_for_provider": "stop_recording_and_discard_any_buffered_audio"}
            return {"say": self.say("unclear"), "recording_allowed": False, "transcription_allowed": False}

        # consent == "consented"
        self.transcript.append({"speaker": "caller", "text": text})
        if self.step == "done":
            return {"say": None, "recording_allowed": True, "transcription_allowed": True}
        if self.step == "timing":
            self.answers["timing_text"] = text
            self.answers["timing"] = classify_timing(text)
        elif self.step == "contact":
            digits = re.sub(r"\D", "", text)
            self.answers["contact"] = text if len(digits) >= 7 else (
                self.caller_number if self.caller_number else None)
            if not self.answers["contact"]:
                return {"say": self.say("contact"), "recording_allowed": True, "transcription_allowed": True}
        else:
            self.answers[self.step] = text
        for nxt in STEPS[STEPS.index(self.step) + 1:]:
            if not self.answers.get(nxt):
                self.step = nxt
                return {"say": self.say(nxt), "recording_allowed": True, "transcription_allowed": True}
        self.step = "done"
        ready = self.lead_record()["job_ready"]
        return {"say": self.say("done" if ready else "done_later"), "recording_allowed": True,
                "transcription_allowed": True, "end_call": True}

    def end(self):
        self.ended = True

    # -- output ------------------------------------------------------------
    def lead_record(self):
        base = {"call_id": self.call_id, "source": "voice-receptionist", "language": self.language,
                "consent_to_recording": self.consent == "consented",
                "demo_note": "Fictional sample data from an ArcherWorks demo example."}
        if self.consent != "consented":
            base.update({"status": "no_lead_consent_declined" if self.consent == "declined"
                         else "no_lead_no_consent",
                         "recorded": False, "transcribed": False, "summary": None,
                         "note": "Caller did not consent. Nothing from the call was recorded, transcribed or stored."})
            return base
        a = self.answers
        complete = all(a.get(k) for k in STEPS)
        ready = bool(complete and a.get("timing") in ("urgent", "this_week"))
        summary = (f"{a['name'] or 'Caller'} called about: {a['need'] or 'not stated'}. "
                   f"Location: {a['location'] or 'not stated'}. "
                   f"Timing: {(a.get('timing') or 'unspecified').replace('_', ' ')}"
                   f"{' (' + a['timing_text'] + ')' if a.get('timing_text') else ''}. "
                   f"Callback: {a['contact'] or 'not given'}.")
        base.update({"status": "qualified_job_ready" if ready else ("incomplete" if not complete else "qualified_not_ready"),
                     "job_ready": ready, "recorded": True, "transcribed": True,
                     "name": a["name"], "need": a["need"], "location": a["location"],
                     "timing": a.get("timing"), "timing_text": a.get("timing_text"),
                     "contact": a["contact"], "summary": summary, "transcript": self.transcript})
        return base


def handle_event(event):
    """Generic event shape:
    {"type": "call_started" | "caller_utterance" | "call_ended",
     "call_id": "...", "language": "en" | "es", "caller_number": "...", "text": "..."}
    Provider payloads can be mapped onto this shape in a thin adapter."""
    call_id = event.get("call_id", "unknown")
    kind = event.get("type")
    if kind == "call_started":
        call = Call(call_id, event.get("language", "en"), event.get("caller_number"))
        CALLS[call_id] = call
        return dict(call.start(), call_id=call_id)
    call = CALLS.get(call_id)
    if call is None:
        return {"call_id": call_id, "error": "unknown call_id"}
    if kind == "caller_utterance":
        return dict(call.utterance(event.get("text", "")), call_id=call_id)
    if kind == "call_ended":
        call.end()
        return {"call_id": call_id, "lead": call.lead_record()}
    return {"call_id": call_id, "error": f"unknown event type {kind!r}"}


def run_mock():
    OUTBOX.mkdir(exist_ok=True)
    for old in OUTBOX.glob("*.json"):
        old.unlink()
    print("Mode: mock (offline, no provider or API calls)\n")
    leads = []
    for sample in sorted((ROOT / "samples").glob("call_*.json")):
        data = json.loads(sample.read_text(encoding="utf-8"))
        print(f"=== {sample.name}: {data['description']} ===")
        lead = None
        for event in data["events"]:
            if event["type"] == "caller_utterance":
                print(f"  Caller: {event['text']}")
            result = handle_event(event)
            if result.get("say"):
                print(f"  Receptionist: {result['say']}")
                print(f"     [recording_allowed={result['recording_allowed']}, "
                      f"transcription_allowed={result['transcription_allowed']}]")
            if "lead" in result:
                lead = result["lead"]
        leads.append(lead)
        (OUTBOX / f"lead_{lead['call_id']}.json").write_text(json.dumps(lead, indent=2, ensure_ascii=False), encoding="utf-8")
        print("  Lead record:")
        print("  " + json.dumps(lead, indent=2, ensure_ascii=False).replace("\n", "\n  ") + "\n")
    print(f"Wrote {len(leads)} lead records to ./outbox/")


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if urlparse(self.path).path != "/voice/events":
            return self._send(404, {"error": "not found"})
        try:
            event = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "invalid JSON"})
        self._send(200, handle_event(event))

    def _send(self, status, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    p = argparse.ArgumentParser(description="ArcherWorks voice receptionist integration demo")
    p.add_argument("--mock", action="store_true", help="replay sample calls offline (default)")
    p.add_argument("--serve", action="store_true", help="run a local event webhook")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8090")))
    args = p.parse_args()
    if args.serve:
        print(f"Voice event webhook on http://localhost:{args.port}/voice/events")
        HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
    else:
        run_mock()


if __name__ == "__main__":
    sys.exit(main())
