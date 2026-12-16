# lead-response-chatbot

A website chat assistant that answers common questions after hours, qualifies the visitor and produces a structured lead. This is an **ArcherWorks-built example demo** for a fictional sample business. All names and messages are sample data.

## What it does

- Greets website visitors and tells them it is an automated AI assistant.
- Answers common questions (hours, service area, services, quotes) from a small set of approved answers. It does not invent prices or promises.
- Qualifies the enquiry by collecting **name, need, location, timing and contact**.
- Handles visitors who describe the problem before giving their name, ask for a person, or mention a possible emergency.
- Outputs a structured lead (JSON) with a status such as `qualified_job_ready`, `qualified_not_ready`, `escalated` or `incomplete`.
- Works in **English and Spanish**, detected from the visitor's first message.

## The business problem it solves

Small service businesses miss leads when enquiries arrive after hours, on weekends, or while the owner is on a job. A slow reply often means the visitor contacts someone else. This demo shows how a website assistant can respond right away, collect the details the owner needs, and hand over a tidy lead instead of a vague message.

## How it works

```mermaid
flowchart LR
    A[Visitor opens website chat] --> B[Assistant answers approved FAQ questions]
    B --> C[Qualify: name, need, location, timing, contact]
    C --> D{Job-ready?}
    D -- Yes --> E[Structured lead: qualified_job_ready]
    D -- No --> F[Structured lead: not ready / escalated / incomplete]
    E --> G[Owner or CRM handoff]
    F --> G
```

The demo is rule-based so it runs offline and behaves the same way every time. A production build can connect a language model for freer conversation while keeping the same qualification steps and approved answers.

## Quick start

Requires Python 3.9 or newer. No packages to install and no API keys.

```bash
# Replay the sample conversations (English, Spanish, planning-ahead)
python3 chatbot.py --mock

# Chat with it yourself in the terminal
python3 chatbot.py --interactive

# Optional: save the leads to ./output/leads.json
python3 chatbot.py --mock --save
```

Optional settings: copy `.env.example` to `.env` to change the sample business name and service area.

## English and Spanish

The assistant replies in the language the visitor writes in. The Spanish replies are written as natural conversational Spanish, not word-for-word translations. Sample conversations for both languages are in `samples/`.

## Files

| File | Purpose |
|---|---|
| `chatbot.py` | The assistant, command-line runner and lead output |
| `samples/` | Sample conversations (fictional data) |
| `.env.example` | Optional settings with placeholder values |

---

Built by ArcherWorks as a demo example — [archerworks.si](https://archerworks.si)
