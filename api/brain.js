// The browser demo's "brain": Gemini classifies what the shopper meant at each step of the call.
import { geminiConfigured, geminiJSON } from "../lib/gemini.js";

const QUESTIONS = {
  intro: "Do you have 30 seconds to confirm your cash-on-delivery order?",
  details: "Shall we go ahead and ship your COD order?",
  address: "Is this delivery address correct?",
  prepaid: "If you pay now by UPI you get a discount. Shall I send the payment link?",
};
const INTENTS = ["yes", "no", "cancel", "address", "later", "human", "angry", "delivery", "returns", "unknown"];

export default async function handler(req, res) {
  if (req.method !== "POST") return res.status(405).json({ error: "POST only" });
  if (!geminiConfigured()) return res.status(503).json({ error: "GEMINI_API_KEY not set" });
  const { state, text } = req.body || {};
  if (!QUESTIONS[state] || typeof text !== "string" || !text.trim() || text.length > 300) {
    return res.status(400).json({ error: "bad input" });
  }
  const prompt = `You classify a shopper's reply on an Indian cash-on-delivery confirmation call. Replies can be English, Hindi (Devanagari) or Hinglish.
The agent asked: "${QUESTIONS[state]}"
The shopper said: "${text.replace(/"/g, "'")}"
Pick exactly one intent from ${JSON.stringify(INTENTS)}:
- yes: agrees / confirms / says go ahead
- no: disagrees with the question (e.g. the address is not correct, or declines the UPI offer)
- cancel: does not want the order at all
- address: wants to change the delivery address
- later: busy, asks to call later
- human: asks for a person / agent / customer care
- angry: abusive or clearly upset
- delivery: asks when it will arrive
- returns: asks about returns or refunds
- unknown: anything else
Return only JSON: {"intent": "<one intent>"}`;
  try {
    const out = await geminiJSON(prompt, { timeoutMs: 7000 });
    const intent = INTENTS.includes(out.intent) ? out.intent : "unknown";
    res.status(200).json({ intent, source: "gemini" });
  } catch (e) {
    res.status(502).json({ error: String(e.message || e).slice(0, 200) });
  }
}
