#!/usr/bin/env python3
"""ArcherWorks CRM handoff flow demo.

Takes structured leads (for example from the lead-response-chatbot demo),
normalizes them into a CRM-ready record, posts each record to a generic CRM
webhook (mocked by default: written to ./outbox/), and alerts the owner only
when the lead is job-ready.

Standard library only; Python 3.9+.
"""
import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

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

REQUIRED = ("name", "need", "location", "timing", "contact")
JOB_READY_TIMING = ("urgent", "this_week")


def normalize(lead):
    """Map an incoming lead to a generic CRM record."""
    return {
        "external_id": lead.get("lead_id"),
        "source": lead.get("source", "unknown"),
        "language": lead.get("language", "en"),
        "contact": {
            "name": lead.get("name"),
            "phone_or_email": lead.get("contact"),
        },
        "job": {
            "need": lead.get("need"),
            "location": lead.get("location"),
            "timing": lead.get("timing") or "unspecified",
            "timing_text": lead.get("timing_text"),
        },
        "questions": lead.get("questions", []),
        "flags": lead.get("flags", []),
        "received_at": lead.get("received_at"),
    }


def assess(record):
    """Decide whether the lead is complete and job-ready, and explain why."""
    values = {
        "name": record["contact"]["name"],
        "contact": record["contact"]["phone_or_email"],
        "need": record["job"]["need"],
        "location": record["job"]["location"],
        "timing": record["job"]["timing"] if record["job"]["timing"] != "unspecified" else None,
    }
    missing = [f for f in REQUIRED if not values[f]]
    reasons = []
    if missing:
        reasons.append("missing: " + ", ".join(missing))
    if record["job"]["timing"] not in JOB_READY_TIMING and "timing" not in missing:
        reasons.append(f"timing is '{record['job']['timing']}', not urgent or this week")
    blocking_flags = [f for f in record["flags"]
                      if f.startswith(("Escalated", "Safety", "Refused", "Consent declined"))]
    if blocking_flags:
        reasons.append("needs a person to review: " + "; ".join(blocking_flags))
    job_ready = not missing and record["job"]["timing"] in JOB_READY_TIMING and not blocking_flags
    if missing:
        status = "incomplete"
    elif job_ready:
        status = "job_ready"
    elif blocking_flags:
        status = "needs_human_review"
    else:
        status = "follow_up_later"
    return {"status": status, "job_ready": job_ready, "reasons": reasons}


def post_to_crm(payload, mode, webhook_url):
    """Send the record to the CRM webhook, or write it to the outbox in mock mode."""
    if mode == "mock" or not webhook_url or "your-" in webhook_url:
        OUTBOX.mkdir(exist_ok=True)
        path = OUTBOX / f"crm_{payload['external_id']}.json"
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return f"mock: written to {path.relative_to(ROOT)}"
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(webhook_url, data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return f"live: CRM webhook responded {resp.status}"


def alert_owner(record, assessment):
    """Owner alert. In this demo it is printed and saved; a real build could send
    an email or SMS through the business's own provider."""
    job = record["job"]
    text = (f"[Job-ready lead] {record['contact']['name']} - {job['need']} "
            f"({job['location']}, {job['timing'].replace('_', ' ')}). "
            f"Contact: {record['contact']['phone_or_email']}")
    OUTBOX.mkdir(exist_ok=True)
    with (OUTBOX / "owner_alerts.log").open("a", encoding="utf-8") as fh:
        fh.write(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {text}\n")
    return text


def process(lead, mode, webhook_url):
    record = normalize(lead)
    assessment = assess(record)
    payload = dict(record, handoff=assessment,
                   handed_off_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    crm_result = post_to_crm(payload, mode, webhook_url)
    alert = alert_owner(record, assessment) if assessment["job_ready"] else None
    return {"external_id": record["external_id"], "status": assessment["status"],
            "job_ready": assessment["job_ready"], "reasons": assessment["reasons"],
            "crm": crm_result, "owner_alert": alert}


def load_leads(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data if isinstance(data, list) else [data]


def main():
    p = argparse.ArgumentParser(description="ArcherWorks CRM handoff flow demo")
    p.add_argument("leads", nargs="?", default=str(ROOT / "samples" / "leads.json"),
                   help="JSON file with one lead or a list of leads")
    p.add_argument("--mock", action="store_true", help="write to ./outbox instead of calling a webhook (default)")
    p.add_argument("--live", action="store_true", help="POST to CRM_WEBHOOK_URL from .env")
    args = p.parse_args()

    mode = "live" if args.live else os.environ.get("DEMO_MODE", "mock")
    if args.mock:
        mode = "mock"
    webhook_url = os.environ.get("CRM_WEBHOOK_URL", "")
    if mode == "live" and (not webhook_url or "your-" in webhook_url):
        print("CRM_WEBHOOK_URL is not set; falling back to mock mode.")
        mode = "mock"

    alerts_log = OUTBOX / "owner_alerts.log"
    if alerts_log.exists():
        alerts_log.unlink()

    print(f"Mode: {mode}\n")
    results = [process(lead, mode, webhook_url) for lead in load_leads(args.leads)]
    for r in results:
        print(f"Lead {r['external_id']}: {r['status']}")
        for reason in r["reasons"]:
            print(f"  - {reason}")
        print(f"  CRM: {r['crm']}")
        print(f"  Owner alert: {r['owner_alert'] or 'none (lead is not job-ready)'}")
        print()
    ready = sum(1 for r in results if r["job_ready"])
    print(f"Processed {len(results)} leads; {ready} owner alert(s) sent for job-ready leads.")


if __name__ == "__main__":
    sys.exit(main())
