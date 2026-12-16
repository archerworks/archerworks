# crm-handoff-flow

Takes a qualified lead, posts it to a generic CRM webhook and alerts the owner **only when the lead is job-ready**. This is an **ArcherWorks-built example demo**. All leads in `samples/` are fictional.

## What it does

- Reads structured leads, such as the JSON produced by the [lead-response-chatbot](../lead-response-chatbot), WhatsApp or voice receptionist demos.
- Normalizes each lead into a generic CRM record (contact, job details, questions, flags).
- Posts every record to a CRM webhook. In mock mode the "post" is written to `./outbox/` instead.
- Checks whether the lead is job-ready and sends an owner alert only in that case.

A lead is **job-ready** when it has a name, need, location, timing and contact, the timing is urgent or this week, and it has no flags that need a person to review (for example an escalation or a possible safety issue). Other leads are still saved to the CRM, marked `follow_up_later`, `incomplete` or `needs_human_review`, without alerting the owner.

## The business problem it solves

Leads are often lost between the first conversation and the owner's follow-up: details sit in a chat log, or the owner gets pinged for every message, including people who are only browsing. This demo shows a clean handoff into the CRM for every lead, while keeping owner alerts for the enquiries that are ready for a job.

## How it works

```mermaid
flowchart LR
    A[Structured lead] --> B[Normalize to CRM record]
    B --> C[Post to CRM webhook]
    B --> D{Job-ready?}
    D -- Yes --> E[Alert the owner]
    D -- No --> F[Save in CRM, no alert]
```

## Quick start

Requires Python 3.9 or newer. No packages to install and no API keys.

```bash
# Process the sample leads offline
python3 crm_handoff.py --mock

# Process a lead file of your own (one lead or a list)
python3 crm_handoff.py path/to/leads.json --mock
```

To post to a real webhook, copy `.env.example` to `.env`, set `CRM_WEBHOOK_URL`, and run with `--live`. If the URL is still a placeholder, the script falls back to mock mode.

In this demo the owner alert is printed and saved to `outbox/owner_alerts.log`. A real build can send it by email or SMS through the business's own provider.

## English and Spanish

Leads keep their `language` field (`en` or `es`) so follow-up can happen in the visitor's language. The sample file includes both English and Spanish leads.

## Files

| File | Purpose |
|---|---|
| `crm_handoff.py` | Normalization, job-ready check, CRM post and owner alert |
| `samples/leads.json` | Five fictional sample leads covering each outcome |
| `.env.example` | Settings with placeholder values |

---

Built by ArcherWorks as a demo example — [archerworks.si](https://archerworks.si)
