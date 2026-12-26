// Creates a LiveKit room token for a visitor and asks LiveKit to dispatch the SpeedBot agent into that room.
import { AccessToken, RoomAgentDispatch, RoomConfiguration } from "livekit-server-sdk";

const ORDERS = new Set(["KS-1042", "KS-1043", "KS-1044"]);

export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  const { LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET } = process.env;
  if (!LIVEKIT_URL || !LIVEKIT_API_KEY || !LIVEKIT_API_SECRET) {
    return res.status(503).json({ error: "LiveKit is not configured" });
  }
  const order = ORDERS.has(String(req.query.order)) ? String(req.query.order) : "KS-1042";
  const lang = req.query.lang === "hi" ? "hi" : "en";
  const rand = Math.random().toString(36).slice(2, 8);
  const room = `speedbot-${Date.now().toString(36)}-${rand}`;
  const identity = `visitor-${rand}`;

  const at = new AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET, { identity, name: "Visitor", ttl: "15m" });
  at.addGrant({ roomJoin: true, room, canPublish: true, canSubscribe: true, canPublishData: true });
  at.roomConfig = new RoomConfiguration({
    agents: [
      new RoomAgentDispatch({
        agentName: process.env.LIVEKIT_AGENT_NAME || "speedbot",
        metadata: JSON.stringify({ order_id: order, language: lang, room, mode: "web" }),
      }),
    ],
  });
  const token = await at.toJwt();
  res.status(200).json({ url: LIVEKIT_URL, token, room, identity });
}
