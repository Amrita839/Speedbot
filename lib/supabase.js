// Tiny Supabase REST helper. Uses the service-role key, so it must only run on the server.

export const supabaseConfigured = () =>
  Boolean(process.env.SUPABASE_URL && process.env.SUPABASE_SERVICE_ROLE_KEY);

function headers(extra = {}) {
  const key = process.env.SUPABASE_SERVICE_ROLE_KEY;
  const h = { apikey: key, "Content-Type": "application/json", ...extra };
  // Legacy service_role keys are JWTs (start with "eyJ") and also go in Authorization.
  // New-style secret keys (sb_secret_...) only need the apikey header.
  if (key.startsWith("eyJ")) h.Authorization = `Bearer ${key}`;
  return h;
}
const base = () => process.env.SUPABASE_URL.replace(/\/$/, "") + "/rest/v1/calls";

export async function insertCall(record) {
  const row = {
    source: record.source,
    room: record.room || null,
    order_id: record.order,
    outcome: record.outcome,
    reason: record.reason || null,
    lang: record.lang,
    quality: record.quality ?? null,
    data: record,
  };
  const res = await fetch(base(), { method: "POST", headers: headers({ Prefer: "return=representation" }), body: JSON.stringify(row) });
  if (!res.ok) throw new Error(`Supabase insert ${res.status}: ${(await res.text()).slice(0, 200)}`);
  const [saved] = await res.json();
  return saved;
}

export async function listCalls({ room, limit = 200 } = {}) {
  const q = new URLSearchParams({ select: "id,created_at,data", order: "created_at.desc", limit: String(limit) });
  if (room) q.set("room", `eq.${room}`);
  const res = await fetch(`${base()}?${q}`, { headers: headers() });
  if (!res.ok) throw new Error(`Supabase list ${res.status}: ${(await res.text()).slice(0, 200)}`);
  const rows = await res.json();
  return rows.map((r) => ({ ...r.data, id: r.id, at: r.data?.at || r.created_at }));
}
