// Call log. POST: save a finished call (after the Gemini judge reviews it). GET: list calls for the dashboard.
import { geminiConfigured } from "../lib/gemini.js";
import { judgeCall } from "../lib/judge.js";
import { insertCall, listCalls, supabaseConfigured } from "../lib/supabase.js";

const OUTCOMES = ["CONFIRMED", "CANCELLED", "CALLBACK", "TRANSFERRED", "NO_RESPONSE"];
const str = (v, n = 200) => (v === null || v === undefined ? null : String(v).slice(0, n));

function clean(b) {
  const transcript = Array.isArray(b.transcript)
    ? b.transcript.slice(0, 80).map((t) => ({ who: t.who === "bot" ? "bot" : "shopper", text: str(t.text, 500) || "" }))
    : [];
  return {
    at: new Date().toISOString(),
    source: ["browser", "sample", "live-voice", "phone"].includes(b.source) ? b.source : "browser",
    room: str(b.room, 80),
    order: str(b.order, 40) || "unknown",
    customer: str(b.customer, 80),
    amount: Number(b.amount) || null,
    lang: b.lang === "hi" ? "hi" : "en",
    outcome: OUTCOMES.includes(b.outcome) ? b.outcome : "CALLBACK",
    reason: str(b.reason),
    addrUpdated: Boolean(b.addrUpdated),
    newAddress: str(b.newAddress, 200),
    prepaid: Boolean(b.prepaid),
    connected: b.connected !== false,
    duration: Number(b.duration) || null,
    avgLatency: b.avgLatency === null || b.avgLatency === undefined ? null : Number(b.avgLatency),
    quality: Number.isFinite(Number(b.quality)) ? Number(b.quality) : null,
    checks: Array.isArray(b.checks)
      ? b.checks.slice(0, 12).filter(Array.isArray).map((c) => [str(c[0], 80) || "", c[1] === null ? null : Boolean(c[1]), str(c[2], 100) || ""])
      : [],
    tags: Array.isArray(b.tags) ? b.tags.slice(0, 10).map((t) => str(t, 80)) : [],
    transcript,
  };
}

export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  try {
    if (req.method === "GET") {
      if (!supabaseConfigured()) return res.status(200).json({ storage: "none", calls: [] });
      const calls = await listCalls({ room: req.query.room ? String(req.query.room) : undefined });
      return res.status(200).json({ storage: "supabase", calls });
    }
    if (req.method !== "POST") return res.status(405).json({ error: "GET or POST only" });

    const record = clean(req.body || {});
    // The agent's or browser's own result stays as the "hint"; the judge reviews the transcript.
    if (geminiConfigured() && record.transcript.length) {
      try {
        const j = await judgeCall({
          transcript: record.transcript,
          order: { id: record.order, customer: record.customer, amount: record.amount },
          hint: { outcome: record.outcome, reason: record.reason },
        });
        record.judge = j;
        if (record.source === "live-voice" || record.source === "phone") {
          // No rule-based checks exist for voice calls, so the judge's checklist is the score.
          record.checks = j.checks;
          record.quality = j.quality;
          record.tags = Array.from(new Set([...(record.tags || []), ...j.tags]));
          if (!record.reason && j.reason) record.reason = j.reason;
        }
      } catch (e) {
        record.judgeError = String(e.message || e).slice(0, 200);
      }
    }
    let saved = null;
    if (supabaseConfigured()) {
      const row = await insertCall(record);
      saved = row?.id ?? null;
    }
    return res.status(200).json({ storage: supabaseConfigured() ? "supabase" : "none", id: saved, call: record });
  } catch (e) {
    return res.status(500).json({ error: String(e.message || e).slice(0, 300) });
  }
}
