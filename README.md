# SpeedBot · AI voice agent for COD confirmation

SpeedBot calls a shopper who placed a cash-on-delivery (COD) order, confirms it in English, Hindi or Hinglish, checks the address, offers a prepaid UPI discount, and handles cancels, callbacks and "let me talk to a human". Every call is **judged by an LLM** (outcome, reason, tags, quality checklist) and lands in a **shared call log** with a dashboard of the metrics a voice team runs on.

**Live demo:** https://speedbot-one.vercel.app/

## Two ways to call

| | Voice call | Browser call |
|---|---|---|
| Ears | Sarvam speech-to-text (auto-detects Hindi / English / Hinglish) | Browser speech recognition, typing, or sample shoppers |
| Brain | Gemini runs the conversation and calls tools | Gemini classifies each reply (Hinglish rules as fallback) |
| Voice | Sarvam text-to-speech | Browser text-to-speech |
| Runs on | LiveKit Agents (Python) + LiveKit Cloud | Vercel |
| After the call | Agent posts transcript → Gemini judge → Supabase | Same |

## Architecture

```
Browser (index.html)
 ├─ /api/health   which services are switched on
 ├─ /api/brain    Gemini: what did the shopper mean? (browser call)
 ├─ /api/token    LiveKit room token + dispatches the "speedbot" agent
 └─ /api/calls    POST: Gemini judge reviews transcript → save to Supabase
                  GET : shared call log for the dashboard
LiveKit Cloud room ── agent/agent.py (Sarvam STT → Gemini LLM + tools → Sarvam TTS)
                      └─ on hang-up: POST /api/calls
```

## Repo layout

| Path | What it is |
|---|---|
| `index.html` | The whole front end: live call, browser call, call report, dashboard |
| `api/` | Vercel serverless functions (Node) |
| `lib/` | Gemini client, LLM judge, Supabase helper |
| `agent/` | LiveKit voice agent (Python), Dockerfile for LiveKit Cloud |
| `supabase/schema.sql` | Call log table |
| `vendor/` | LiveKit browser client (Apache-2.0) |
| `SETUP.md` | Step-by-step accounts, keys and deployment |

## The agent's tools

`confirm_order`, `cancel_order(reason)`, `update_address(new_address)`, `send_prepaid_link`, `schedule_callback`, `transfer_call(reason)`, `end_call`, `detected_answering_machine`. The same agent can dial real phone numbers over a SIP trunk (set `SIP_OUTBOUND_TRUNK_ID` and dispatch with a `phone_number`).

## Quality checklist (scored by the Gemini judge)

Said it's an AI in the first line · read back the order and amount · confirmed the address · handled questions correctly · max one reprompt per question · never asked for OTP/card/password · clear outcome. Browser calls also get rule checks for latency and call length.

## Run it

See **[SETUP.md](SETUP.md)**. Without any keys the browser call and sample calls still work (keyword rules + browser voice). Sample calls show on the dashboard only when **Include sample data** is ticked.

## Roadmap

- [ ] Push tags to real Shopify orders; WhatsApp heads-up before the call
- [ ] Simulated-shopper test suite that gates every prompt change (bot quality checker v2)
- [ ] Indian SIP trunk for real phone calls, with TRAI-compliant number series and pre-declaration
- [ ] Measure turn latency on live calls from LiveKit metrics

## Credits

Built by [Amrita Kumari](https://www.linkedin.com/in/amrita-kumari-9026712b7/). Voice agent adapted from LiveKit's [`outbound-caller-python`](https://github.com/livekit-examples/outbound-caller-python) (MIT, see `agent/LICENSE-livekit-example`). LiveKit browser client in `vendor/` (Apache-2.0). Store, orders and shoppers in the demo are fictional; SpeedBot is not affiliated with any company.
