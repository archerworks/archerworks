# whatsapp-qualifier-bot

A webhook handler shaped for the **WhatsApp Business Cloud API** that runs a short English/Spanish qualifying conversation and builds a structured lead. This is an **ArcherWorks-built example demo** for a fictional sample business. All numbers and messages are sample data.

## What it does

- Handles the Cloud API webhook verification request (`GET /webhook` with `hub.mode`, `hub.verify_token` and `hub.challenge`).
- Receives incoming message notifications (`POST /webhook`), ignores delivery status updates, and can check the `X-Hub-Signature-256` signature when an app secret is configured.
- Detects English or Spanish from the first message, or asks which language the person prefers.
- Qualifies the enquiry: **name, need, location and timing**. The sender's WhatsApp number is used as the contact.
- Keeps a problem described in the opening message as the need, so the person is not asked twice.
- Respects **STOP** opt-outs and flags people who ask for a person.
- Prepares reply payloads in the Cloud API send format. In this demo they are saved to `./outbox/` and not sent.

## The business problem it solves

Many customers prefer to message a business rather than fill in a form or call, and messages often arrive outside business hours. If nobody replies quickly, the enquiry goes cold. This demo shows how an automated WhatsApp conversation can reply right away, collect the key details and pass a clear lead to the owner.

## How it works

```mermaid
sequenceDiagram
    participant C as Customer on WhatsApp
    participant W as WhatsApp Cloud API
    participant B as Qualifier bot webhook
    C->>W: Sends a message
    W->>B: POST /webhook (message notification)
    B->>B: Detect language, ask next qualifying question
    B-->>W: Reply payload (saved to outbox in mock mode)
    W-->>C: Reply
    B->>B: Build structured lead when details are complete
```

## Quick start

Requires Python 3.9 or newer. No packages to install and no API keys.

```bash
# Replay sample webhook notifications offline (English, Spanish, language choice)
python3 whatsapp_bot.py --mock

# Optional: run the webhook locally to inspect request and response shapes
python3 whatsapp_bot.py --serve --port 8080
```

With the local server running, you can test verification:

```bash
curl "http://localhost:8080/webhook?hub.mode=subscribe&hub.verify_token=your_verify_token_here&hub.challenge=1234"
```

Copy `.env.example` to `.env` to set the verify token and other placeholders. Connecting a real WhatsApp Business number is outside this demo.

## English and Spanish

If the first message is clearly English or Spanish, the bot continues in that language. Otherwise it greets in both languages and asks the person to reply 1 for English or 2 para español.

## Files

| File | Purpose |
|---|---|
| `whatsapp_bot.py` | Webhook verification, message handling, conversation logic, mock runner and local server |
| `samples/` | Sample conversations (fictional data) |
| `.env.example` | Settings and token placeholders |

---

Built by ArcherWorks as a demo example — [archerworks.si](https://archerworks.si)
