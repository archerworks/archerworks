#!/usr/bin/env python3
"""ArcherWorks lead-response chatbot demo.

A small, rule-based website chat assistant for a sample local service business.
It answers common after-hours questions from an approved FAQ, then qualifies the
visitor (name, need, location, timing, contact) and prints a structured lead.

Runs offline in mock mode (the default). Standard library only; Python 3.9+.
"""
import argparse
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_env(path=ROOT / ".env"):
    """Minimal .env reader (no dependency). Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env()

BUSINESS = {
    "name": os.environ.get("BUSINESS_NAME", "Sample Home Services (demo business)"),
    "service_area": os.environ.get("SERVICE_AREA", "Springfield and nearby towns (sample area)"),
    "hours": {"en": "Monday to Friday, 8 AM to 5 PM", "es": "de lunes a viernes, de 8 AM a 5 PM"},
}

T = {
    "en": {
        "greeting": "Hi, I'm the automated assistant for {biz}. I'm an AI assistant, not a person. "
                    "Our office is open {hours}, but I can help right now. What can I do for you?",
        "name": "Happy to help. What's your name?",
        "need": "Thanks, {name}. What do you need help with?",
        "location": "Which town or area is the job in?",
        "timing": "When do you need this done? For example: today, this week, or just planning ahead.",
        "contact": "What's the best phone number or email for the owner to reach you?",
        "bad_contact": "Sorry, I didn't catch a phone number or email. Could you share one so the owner can follow up?",
        "done_ready": "Thank you, {name}. I've passed your request to the owner, who will follow up using the contact you gave. Is there anything else you'd like to ask?",
        "done_planning": "Thank you, {name}. I've noted your request for the owner. Is there anything else you'd like to ask?",
        "fallback": "I can't answer that one reliably, so I'll flag it for the owner to answer. Meanwhile, I can take your details.",
        "handoff": "Of course. I'll flag this chat so a person can follow up with you.",
        "refused": "I'm not able to help with that here, but I can pass a message to the owner.",
        "emergency": "If anyone is in danger, please call 911 now. I'll mark this as urgent for the owner.",
        "farewell": "Thanks for stopping by. Have a good day.",
    },
    "es": {
        "greeting": "Hola, soy el asistente automatizado de {biz}. Soy un asistente de IA, no una persona. "
                    "La oficina atiende {hours}, pero puedo ayudarle ahora mismo. ¿En qué puedo ayudarle?",
        "name": "Con gusto le ayudo. ¿Cuál es su nombre?",
        "need": "Gracias, {name}. ¿Qué necesita?",
        "location": "¿En qué ciudad o zona está el trabajo?",
        "timing": "¿Para cuándo lo necesita? Por ejemplo: hoy, esta semana o solo está planeando.",
        "contact": "¿Cuál es el mejor teléfono o correo electrónico para que el dueño se comunique con usted?",
        "bad_contact": "Disculpe, no reconocí un teléfono o correo. ¿Puede compartirme uno para que el dueño le responda?",
        "done_ready": "Gracias, {name}. Envié su solicitud al dueño, quien le responderá por el contacto que nos dio. ¿Tiene otra pregunta?",
        "done_planning": "Gracias, {name}. Anoté su solicitud para el dueño. ¿Tiene otra pregunta?",
        "fallback": "No puedo responder eso con seguridad, así que lo marcaré para que el dueño le responda. Mientras tanto, puedo tomar sus datos.",
        "handoff": "Claro. Marcaré este chat para que una persona le responda.",
        "refused": "No puedo ayudarle con eso aquí, pero puedo pasarle un mensaje al dueño.",
        "emergency": "Si alguien está en peligro, llame al 911 ahora. Marcaré esto como urgente para el dueño.",
        "farewell": "Gracias por escribirnos. Que tenga un buen día.",
    },
}

# Approved answers only. The assistant does not invent prices or promises.
FAQ = [
    ("hours", r"\b(hours|open|closed|horario|abren|abierto|cierran)\b",
     {"en": "Our office hours are {hours}. Outside those hours I can still answer questions and take your details.",
      "es": "Nuestro horario de oficina es {hours}. Fuera de ese horario igual puedo responder preguntas y tomar sus datos."}),
    ("area", r"\b(area|serve|service area|cover|zona|atienden|[aá]rea|cobertura)\b",
     {"en": "The sample service area for this demo is {area}.",
      "es": "La zona de servicio de ejemplo en esta demo es {area}."}),
    ("services", r"\b(services|what do you do|offer|servicios|qu[eé] hacen|ofrecen)\b",
     {"en": "This sample business handles repairs, installations and maintenance for homes. Tell me what you need and I'll pass it on.",
      "es": "Este negocio de ejemplo hace reparaciones, instalaciones y mantenimiento para hogares. Dígame qué necesita y lo paso al dueño."}),
    ("pricing", r"\b(price|pricing|cost|quote|estimate|how much|precio|cuesta|cotizaci[oó]n|presupuesto)\b",
     {"en": "The owner provides quotes after reviewing the job, so I can't give prices here. I can collect your details so they can follow up.",
      "es": "El dueño da las cotizaciones después de revisar el trabajo, así que no puedo dar precios aquí. Puedo tomar sus datos para que le responda."}),
]

HUMAN_RE = r"\b(human|person|someone real|representative|agent|persona|humano|alguien real|representante)\b"
REFUSE_RE = r"\b(refund|discount|card number|credit card|reembolso|descuento|tarjeta)\b"
EMERGENCY_RE = r"\b(gas leak|smell gas|fire|flooding|fuga de gas|olor a gas|incendio|inundaci[oó]n)\b"
SPANISH_HINTS = r"\b(hola|buenas|necesito|quiero|gracias|ayuda|espa[nñ]ol|hoy|mañana|semana|nombre|tengo|fuga|reparar|cuánto|cuanto)\b|[¿¡]"
NEED_HINT_RE = r"\b(need|want|thinking|looking|leak\w*|repair|broken|replace|install\w*|fix|problem|help with|necesito|quiero|pensando|busco|fuga|reparar|arreglar|cambiar|problema)\b"
END_RE = r"^\s*(bye|goodbye|thanks,? bye|no,? thanks|adi[oó]s|chao|gracias,? adi[oó]s|no,? gracias|exit|quit)\s*[.!]?\s*$"

TIMING = [
    ("urgent", r"\b(emergency|urgent|asap|right now|immediately|today|tonight|now|emergencia|urgente|ya|ahora|hoy|esta noche|inmediatamente)\b"),
    ("this_week", r"\b(this week|tomorrow|few days|soon|couple of days|esta semana|mañana|pronto|unos d[ií]as)\b"),
    ("planning", r"\b(planning|later|next month|next year|no rush|just looking|just thinking|quote|estimate|planeando|planificando|m[aá]s adelante|pr[oó]ximo mes|pr[oó]ximo a[nñ]o|sin prisa|cotizaci[oó]n|presupuesto)\b"),
]


def detect_language(text, default="en"):
    return "es" if re.search(SPANISH_HINTS, text, re.I) else default


def classify_timing(text):
    for label, pattern in TIMING:
        if re.search(pattern, text, re.I):
            return label
    return "unspecified"


def valid_contact(text):
    if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text):
        return True
    digits = re.sub(r"\D", "", text)
    return len(digits) >= 7


class ChatSession:
    """One website chat. Steps: greeting -> name -> need -> location -> timing -> contact -> done."""

    def __init__(self, language=None, channel="website-chat"):
        self.language = language  # None = auto-detect from the first message
        self.channel = channel
        self.step = "start"
        self.lead = {"name": None, "need": None, "location": None, "timing": None,
                     "timing_text": None, "contact": None}
        self.questions = []
        self.flags = []
        self.transcript = []

    # -- helpers -----------------------------------------------------------
    def t(self, key, **kw):
        lang = self.language or "en"
        return T[lang][key].format(biz=BUSINESS["name"], hours=BUSINESS["hours"][lang],
                                   area=BUSINESS["service_area"], **kw)

    def flag(self, text):
        if text not in self.flags:
            self.flags.append(text)

    def ask_next(self):
        """Move to the next missing qualification field and return the question."""
        for field in ("name", "need", "location", "timing", "contact"):
            if not self.lead[field]:
                self.step = field
                return self.t(field, name=self.lead["name"] or "")
        return self.finish()

    def finish(self):
        self.step = "done"
        key = "done_ready" if self.is_job_ready() else "done_planning"
        return self.t(key, name=self.lead["name"])

    def is_job_ready(self):
        l = self.lead
        complete = all(l[f] for f in ("name", "need", "location", "timing", "contact"))
        return bool(complete and l["timing"] in ("urgent", "this_week")
                    and "Safety: possible emergency" not in self.flags)

    def faq_answer(self, text):
        for topic, pattern, answers in FAQ:
            if re.search(pattern, text, re.I):
                lang = self.language or "en"
                return answers[lang].format(hours=BUSINESS["hours"][lang], area=BUSINESS["service_area"])
        return None

    # -- main entry --------------------------------------------------------
    def handle(self, text):
        text = text.strip()
        self.transcript.append({"role": "visitor", "text": text})
        if self.language is None:
            self.language = detect_language(text)
        reply = self._handle(text)
        self.transcript.append({"role": "assistant", "text": reply})
        return reply

    def _handle(self, text):
        if re.search(END_RE, text, re.I):
            return self.t("farewell")
        prefix = ""
        if re.search(EMERGENCY_RE, text, re.I):
            self.flag("Safety: possible emergency")
            prefix = self.t("emergency") + " "
        if re.search(REFUSE_RE, text, re.I):
            self.flag("Refused: refund, discount or payment details")
            return prefix + self.t("refused")
        if re.search(HUMAN_RE, text, re.I) and self.step != "name":
            self.flag("Escalated: visitor asked for a person")

        # Answer approved FAQ questions at any point.
        answer = self.faq_answer(text)
        if answer and self.step in ("start", "done"):
            self.questions.append(text)
            if self.step == "start":
                return prefix + answer + " " + self.ask_next()
            return prefix + answer
        if answer:
            self.questions.append(text)
            return prefix + answer + " " + self.t(self.step if self.step != "contact" else "contact",
                                                  name=self.lead["name"] or "")

        if self.step == "start":
            greeting_only = re.fullmatch(r"\W*(hi|hello|hey|hola|buenas(\s+(tardes|noches|d[ií]as))?)\W*", text, re.I)
            if len(text.split()) >= 3 and not greeting_only:
                # The first message describes a problem: keep it as the need.
                self.lead["need"] = text
                return prefix + self.ask_next()
            return prefix + self.t("greeting") + " " + self.ask_next()

        if self.step == "name" and not self.lead["need"] and (
                re.search(NEED_HINT_RE, text, re.I)
                or (len(text.split()) >= 4 and classify_timing(text) != "unspecified")):
            # The visitor described the problem instead of giving a name.
            self.lead["need"] = text
            return prefix + self.t("name")

        if self.step == "done" and "Escalated: visitor asked for a person" in self.flags \
                and re.search(HUMAN_RE, text, re.I):
            return prefix + self.t("handoff")

        if self.step == "done":
            self.questions.append(text)
            self.flag("Follow-up question after qualification")
            return prefix + self.t("fallback")

        if self.step == "contact":
            if not valid_contact(text):
                return prefix + self.t("bad_contact")
            self.lead["contact"] = text
            return prefix + self.finish()

        if self.step == "timing":
            self.lead["timing_text"] = text
            self.lead["timing"] = classify_timing(text)
            return prefix + self.ask_next()

        self.lead[self.step] = text
        return prefix + self.ask_next()

    # -- output ------------------------------------------------------------
    def structured_lead(self):
        l = self.lead
        complete = all(l[f] for f in ("name", "need", "location", "timing", "contact"))
        if "Safety: possible emergency" in self.flags:
            status = "urgent_safety_review"
        elif not complete:
            status = "incomplete"
        elif self.is_job_ready():
            status = "qualified_job_ready"
        else:
            status = "qualified_not_ready"
        if any(f.startswith("Escalated") for f in self.flags):
            status = "escalated"
        return {
            "lead_id": "demo-" + uuid.uuid4().hex[:8],
            "source": self.channel,
            "language": self.language or "en",
            "status": status,
            "job_ready": self.is_job_ready(),
            "name": l["name"],
            "need": l["need"],
            "location": l["location"],
            "timing": l["timing"],
            "timing_text": l["timing_text"],
            "contact": l["contact"],
            "questions": self.questions,
            "flags": self.flags,
            "received_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "demo_note": "Fictional sample data from an ArcherWorks demo example.",
        }


def run_conversation(messages, language=None, channel="website-chat", echo=True):
    session = ChatSession(language=language, channel=channel)
    for msg in messages:
        if echo:
            print(f"Visitor:   {msg}")
        reply = session.handle(msg)
        if echo:
            print(f"Assistant: {reply}\n")
    return session.structured_lead()


def interactive(language=None):
    session = ChatSession(language=language)
    print(session.t("greeting"))
    session.step = "name"
    print("Assistant:", session.t("name"))
    try:
        while True:
            text = input("You: ")
            if not text.strip():
                continue
            print("Assistant:", session.handle(text))
            if re.search(END_RE, text, re.I):
                break
    except (EOFError, KeyboardInterrupt):
        print()
    print("\nStructured lead:")
    print(json.dumps(session.structured_lead(), indent=2, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description="ArcherWorks lead-response chatbot demo")
    p.add_argument("--mock", action="store_true", help="replay the sample conversations offline (default)")
    p.add_argument("--interactive", action="store_true", help="chat in the terminal")
    p.add_argument("--lang", choices=["en", "es"], help="force a language (default: auto-detect)")
    p.add_argument("--samples", default=str(ROOT / "samples"), help="folder with sample conversations")
    p.add_argument("--save", action="store_true", help="also write leads to ./output/")
    args = p.parse_args()

    mode = os.environ.get("DEMO_MODE", "mock")
    if mode != "mock":
        print(f"DEMO_MODE={mode!r}: this demo only implements offline mock mode; continuing in mock mode.")

    if args.interactive:
        interactive(args.lang)
        return

    leads = []
    for sample in sorted(Path(args.samples).glob("conversation_*.json")):
        data = json.loads(sample.read_text(encoding="utf-8"))
        print(f"=== {sample.name}: {data.get('description', '')} ===\n")
        lead = run_conversation(data["messages"], language=args.lang or data.get("language"))
        leads.append(lead)
        print("Structured lead:")
        print(json.dumps(lead, indent=2, ensure_ascii=False))
        print()
    if args.save:
        out = ROOT / "output"
        out.mkdir(exist_ok=True)
        (out / "leads.json").write_text(json.dumps(leads, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Saved {len(leads)} leads to {out / 'leads.json'}")
    if not leads:
        print("No sample conversations found.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
