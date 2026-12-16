# voice-receptionist-integration

A provider-agnostic webhook example for an AI voice receptionist. It **discloses recording and asks for consent before anything is recorded or transcribed**, respects a "no" answer, and summarizes consented calls into a lead record. This is an **ArcherWorks-built example demo** for a fictional sample business. All names and numbers are sample data.

## What it does

- Answers a new call with a greeting that says the caller is speaking with an automated assistant, discloses that the call may be recorded and transcribed, and asks for a yes or no.
- Keeps recording and transcription switched off until the caller clearly says **yes**.
- If the caller says **no**, or does not clearly agree after a second prompt, nothing from the call is recorded, transcribed, stored or summarized. The caller is told how to reach the office during office hours, and the call ends.
- After consent, collects name, need, location, timing and a callback number, then writes a lead record with a short summary and the transcript.
- Speaks **English and Spanish**.

The event format is generic (`call_started`, `caller_utterance`, `call_ended`), so it can sit behind different voice AI platforms. Retell is one example of a platform that can call custom tools or webhooks during a call. A thin adapter can map a provider's payloads onto this format.

## Consent and recording

Every response includes `recording_allowed` and `transcription_allowed`, which stay `false` until consent is given. When consent is declined, the response also asks the provider to stop recording and discard any buffered audio. A real deployment should also configure the voice platform itself not to record before consent, and should follow the recording and consent laws that apply where the business and its callers are located.

## The business problem it solves

Calls that come in after hours, or while the owner is busy, often go to voicemail, and many callers do not leave a message. This demo shows how a voice receptionist can answer, ask for recording consent up front, collect the details the owner needs and turn the call into a clear lead summary.

## How it works

```mermaid
flowchart TD
    A[Call starts] --> B[Greeting: disclose recording and ask for consent]
    B --> C{Caller agrees?}
    C -- No or unclear --> D[No recording or transcription. Offer office hours. End call]
    D --> E[Lead record: consent declined, nothing stored]
    C -- Yes --> F[Recording and transcription may start]
    F --> G[Collect name, need, location, timing, callback]
    G --> H[Lead record with summary and transcript]
```

## Quick start

Requires Python 3.9 or newer. No packages to install and no API keys.

```bash
# Replay the sample calls offline: consent in English and Spanish,
# a declined call, and a caller who never clearly agrees
python3 voice_receptionist.py --mock

# Optional: run the event webhook locally
python3 voice_receptionist.py --serve --port 8090
```

Copy `.env.example` to `.env` to change the sample business name. Provider keys are placeholders only and are not used.

## English and Spanish

The greeting and questions are available in English and Spanish. Set `"language": "es"` in the `call_started` event for Spanish. The sample calls include both languages.

## Files

| File | Purpose |
|---|---|
| `voice_receptionist.py` | Consent logic, conversation flow, lead summary, mock runner and local webhook |
| `samples/` | Four sample calls (fictional data) |
| `.env.example` | Settings and placeholder values |

---

Built by ArcherWorks as a demo example — [archerworks.si](https://archerworks.si)
