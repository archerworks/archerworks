# ArcherWorks

**AI lead-response systems and Shopify/web builds since 1999. English & Spanish.**

ArcherWorks ([archerworks.si](https://archerworks.si)) is a DBA of Meta Deviant Universe LLC, run by Joe Caldwell. We build assistants that answer new enquiries quickly, including after hours, ask the right qualifying questions, and hand the business owner a clear, structured lead. We also design and build websites and Shopify stores. ArcherWorks scopes, directs and reviews every build.

- Website: **[archerworks.si](https://archerworks.si)**
- Live demos: **[archerworks.si/demos/](https://archerworks.si/demos/)**
- Conversations in **English and Spanish**
- Websites and e-commerce **since 1999**
- Repository: [github.com/archerworks/archerworks](https://github.com/archerworks/archerworks)

## What's in this repository

This repository holds **ArcherWorks example demos** that show how our lead-response systems are put together. They are not client projects. Every business, name, number and message in them is fictional sample data.

| Folder | Demo | What it does |
|---|---|---|
| [`lead-response-chatbot`](./lead-response-chatbot) | Lead-response chatbot | A website chat assistant that answers after-hours questions from approved answers, qualifies the visitor (name, need, location, timing, contact) and outputs a structured lead. Handles requests for a person and possible emergencies. English and Spanish. |
| [`crm-handoff-flow`](./crm-handoff-flow) | CRM handoff | Takes a qualified lead, normalizes it into a CRM record, posts it to a CRM webhook (written to an outbox in mock mode) and alerts the owner **only when the lead is job-ready**. |
| [`whatsapp-qualifier-bot`](./whatsapp-qualifier-bot) | WhatsApp qualifier | A webhook handler shaped for the WhatsApp Business Cloud API. It verifies the endpoint, runs a short English/Spanish qualifying conversation, respects STOP opt-outs and builds a structured lead. Replies are saved to an outbox, not sent. |
| [`voice-receptionist-integration`](./voice-receptionist-integration) | Voice receptionist | A provider-agnostic webhook for an AI voice receptionist. It discloses recording and asks for consent **before** anything is recorded or transcribed, respects a "no", and summarizes consented calls into a lead record. English and Spanish. |
| [`lead-filters`](./lead-filters) | Lead filters | Lead-scoring filters, a budget-floor check and a chat approval step, so only fitting leads reach the owner and no drafted reply goes out without the owner's yes. |

Together they form one flow: a lead arrives by website chat, WhatsApp or phone, is qualified and scored, is handed to the CRM, and reaches the owner with the details needed to follow up.

## How to run the demos

Every demo is written in Python, uses only the standard library, and runs **offline in mock mode with no API keys or accounts**. Requires Python 3.9 or newer.

```bash
git clone https://github.com/archerworks/archerworks.git
cd archerworks

# Lead-response chatbot: replay sample conversations, or chat with it yourself
cd lead-response-chatbot && python3 chatbot.py --mock
python3 chatbot.py --interactive
cd ..

# CRM handoff: process the sample leads
cd ../crm-handoff-flow && python3 crm_handoff.py --mock && cd ..

# WhatsApp qualifier: replay sample webhook notifications
cd whatsapp-qualifier-bot && python3 whatsapp_bot.py --mock && cd ..

# Voice receptionist: replay sample calls (consent given, declined, unclear)
cd voice-receptionist-integration && python3 voice_receptionist.py --mock && cd ..

# Lead filters: scoring, budget floor and owner approval on sample leads
cd lead-filters && python3 demo.py && cd ..
```

Each demo folder has its own README with details, its `.env.example` with placeholder settings, and sample data in `samples/`. To change settings, copy a folder's `.env.example` to `.env` in that folder. Real `.env` files are excluded from version control by `.gitignore`.

## Configuration and secrets

No credentials are stored in this repository. Every key, token and webhook value in the `.env.example` files is a placeholder. The root [`.env.example`](./.env.example) lists every setting the demos read.

## License

Released under the MIT License. See the `LICENSE` file in each demo folder. Copyright (c) 2026 ArcherWorks (Meta Deviant Universe LLC).

---

**ArcherWorks** · AI lead-response systems and Shopify/web builds since 1999 · English & Spanish
[archerworks.si](https://archerworks.si) · [Live demos](https://archerworks.si/demos/)
