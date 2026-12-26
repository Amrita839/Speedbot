// Tells the page which services are configured, so it can switch features on.
import { geminiConfigured, geminiModel } from "../lib/gemini.js";
import { supabaseConfigured } from "../lib/supabase.js";

export default function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  res.status(200).json({
    ok: true,
    gemini: geminiConfigured(),
    model: geminiConfigured() ? geminiModel() : null,
    supabase: supabaseConfigured(),
    livekit: Boolean(process.env.LIVEKIT_URL && process.env.LIVEKIT_API_KEY && process.env.LIVEKIT_API_SECRET),
  });
}
