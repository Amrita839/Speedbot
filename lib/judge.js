// LLM judge: reads a finished call transcript and writes the outcome, tags and a quality checklist.
import { geminiJSON } from "./gemini.js";

const OUTCOMES = ["CONFIRMED", "CANCELLED", "CALLBACK", "TRANSFERRED", "NO_RESPONSE"];
export const CHECKS = [
  "Said it's an AI in the first line",
  "Read back the order and amount",
  "Confirmed the delivery address",
  "Handled the shopper's questions correctly",
  "No more than one reprompt per question",
  "Never asked for OTP, card or password",
  "Clear outcome reached",
];

export async function judgeCall({ transcript, order, hint }) {
  const lines = transcript
    .slice(0, 60)
    .map((t) => `${t.who === "bot" ? "AGENT" : "SHOPPER"}: ${String(t.text).slice(0, 400)}`)
    .join("\n");
  const prompt = `You are a QA reviewer for an AI voice agent that confirms cash-on-delivery (COD) orders for an Indian D2C brand.
The agent should: say it is an AI, read back the items and COD amount, confirm the address (or take a new one), offer a prepaid UPI discount once, and close.
It must hand off to a human if asked or if the shopper is upset, schedule a callback if the shopper is busy, and record a cancel reason.

Order: ${JSON.stringify(order || {})}
Agent's own recorded result (may be wrong): ${JSON.stringify(hint || {})}

Transcript:
${lines}

Return only JSON with this shape:
{
 "outcome": one of ${JSON.stringify(OUTCOMES)},
 "reason": short reason for cancel/transfer/callback, or null,
 "address_updated": true/false,
 "prepaid_accepted": true/false,
 "checks": [ {"name": <exactly one of ${JSON.stringify(CHECKS)}>, "pass": true | false | null, "note": "<10 words max>"} ... one per check, null = not applicable ],
 "summary": "one sentence on how the call went and what to fix"
}`;
  const out = await geminiJSON(prompt, { timeoutMs: 12000 });
  const outcome = OUTCOMES.includes(out.outcome) ? out.outcome : hint?.outcome || "CALLBACK";
  const checks = CHECKS.map((name) => {
    const c = (out.checks || []).find((x) => x && x.name === name);
    return [name, c ? (c.pass === null ? null : Boolean(c.pass)) : null, c?.note || ""];
  });
  const applicable = checks.filter((c) => c[1] !== null);
  const quality = applicable.length ? Math.round((applicable.filter((c) => c[1]).length / applicable.length) * 100) : null;
  const slug = (s) => String(s || "other").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const tags = [`speedbot:${outcome.toLowerCase()}`];
  if (outcome === "CANCELLED") tags.push(`speedbot:reason:${slug(out.reason)}`);
  if (outcome === "TRANSFERRED") tags.push(`speedbot:xfer:${slug(out.reason)}`);
  if (out.address_updated) tags.push("speedbot:address-updated");
  if (out.prepaid_accepted) tags.push("speedbot:prepaid-link-sent");
  return {
    outcome,
    reason: out.reason || null,
    addrUpdated: Boolean(out.address_updated),
    prepaid: Boolean(out.prepaid_accepted),
    checks,
    quality,
    tags,
    summary: String(out.summary || "").slice(0, 300),
  };
}
