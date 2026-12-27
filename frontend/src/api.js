// Tiny fetch wrapper. Errors from the backend carry a friendly `detail` message.
export const BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function req(path, opts = {}) {
  let r;
  try { r = await fetch(BASE + path, opts); }
  catch { throw new Error("Cannot reach the backend. Is `docker compose up` running?"); }
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch {}
    throw new Error(msg);
  }
  return r.json();
}
const json = (method) => (p, b) => req(p, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(b || {}) });
export const get = (p) => req(p);
export const post = json("POST");
export const patch = json("PATCH");
export const del = (p) => req(p, { method: "DELETE" });
export const upload = (p, form) => req(p, { method: "POST", body: form });
