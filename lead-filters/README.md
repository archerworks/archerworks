# lead-filters

Lead-scoring filters, a budget-floor check and a chat approval step for ArcherWorks. They are small, run offline and need no outside services. They are an **ArcherWorks example**, and every lead in `samples/` is fictional sample data.

## What each piece does

| File | What it does |
|---|---|
| `lead_scoring.py` | **Lead-scoring filters.** Cleans up each lead, then runs quick checks before scoring: skips duplicates and leads already contacted, drops listing or category pages and article pages, and drops posts that are not a fit (for example unpaid or equity-only work). Leads that pass get a 0-100 score from buying-intent signals in English and Spanish, adjusted for how trustworthy the source is. The score decides the lane: below 60 archived, 60-69 quarantine (owner reviews), 70-79 review, 80+ drafted for approval. |
| `budget_floor.py` | **Budget-floor logic.** Reads the budget stated in a post (`$600`, `$3,000`, `$5k`, `500 USD`, hourly rates) and rejects the lead before scoring only if a budget is stated **and** it is below the floor. If no budget is mentioned, the lead passes and scoring decides. The floor defaults to $250, the lowest ArcherWorks package, and can be changed with `BUDGET_FLOOR`. |
| `chat_approval.py` | **Chat approval (owner chat adapter).** A drafted reply is posted to the owner's private chat and kept as pending. Nothing goes to a client until the owner replies: **YES** approves the newest pending draft, **NO** rejects it, **EDIT [instructions]** notes changes, **NEXT** skips it, **STATUS** shows counts. Replies from any other chat are ignored. |
| `demo.py` | Runs all three on the sample leads and replays sample owner replies. |

The scoring step is rule-based, so it runs offline with no model or API keys.

## Quick start

Requires Python 3.9 or newer. No packages to install.

```bash
python3 demo.py
```

Mock mode is the default. Chat messages are written to `./outbox/chat_messages.log` and nothing is sent. Copy `.env.example` to `.env` to change the budget floor, the score bands, or to add placeholders for the chat approval adapter.

## Files

| File | Purpose |
|---|---|
| `lead_scoring.py`, `budget_floor.py`, `chat_approval.py` | The three pieces described above |
| `demo.py` | Offline demo runner |
| `samples/` | Sample leads and owner replies (fictional data) |
| `.env.example` | Settings and token placeholders |

---

Built by ArcherWorks as a demo example — [archerworks.si](https://archerworks.si)
