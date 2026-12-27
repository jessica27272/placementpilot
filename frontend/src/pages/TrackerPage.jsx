import { useEffect, useState } from "react";
import { del, get, patch, post } from "../api";
import { Err } from "../components/Bits.jsx";

const COLS = ["saved", "applied", "interview", "offer", "rejected"];
const URL = /(https?:\/\/\S+)/;

// One alert = header + job blocks. Every link is clickable, each job on its own spaced block.
function Note({ n, onRead }) {
  const [head, ...jobs] = n.message.split("\n\n");
  return (
    <div className={"rounded-xl border p-4 text-sm space-y-3 " + (n.is_read ? "border-ink/10 bg-white" : "border-pilot/40 bg-pilot/[0.04]")}>
      <div className="flex justify-between gap-2">
        <b className="font-display">{head}</b>
        {!n.is_read && <button className="text-xs underline text-ink/50" onClick={() => onRead(n.id)}>mark read</button>}
      </div>
      {jobs.map((block, i) => {
        const [title, meta, link] = block.split("\n");
        return (
          <div key={i} className="border-l-2 border-pilot/30 pl-3 space-y-1">
            <div className="font-semibold">{title}</div>
            {meta && <div className="text-ink/60">{meta}</div>}
            {link && (URL.test(link)
              ? <div><a className="text-pilot underline break-all" href={link.match(URL)[1]} target="_blank" rel="noreferrer">Open job</a></div>
              : <div>{link}</div>)}
          </div>);
      })}
    </div>
  );
}

export default function TrackerPage({ student }) {
  const [apps, setApps] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [notes, setNotes] = useState([]);
  const [form, setForm] = useState({ title: "", company: "", url: "" });
  const [q, setQ] = useState("");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const sid = student.id;

  const load = () => Promise.all([get(`/applications?student_id=${sid}`), get(`/alerts?student_id=${sid}`), get(`/notifications?student_id=${sid}`)])
    .then(([a, b, c]) => { setApps(a); setAlerts(b); setNotes(c); }).catch((x) => setErr(x.message));
  useEffect(() => { load(); }, []);

  const add = async () => { await post("/applications", { student_id: sid, ...form }); setForm({ title: "", company: "", url: "" }); load(); };
  const move = async (a, status) => { await patch(`/applications/${a.id}`, { status }); load(); };
  const note = async (a) => { const n = prompt("Notes", a.notes); if (n !== null) { await patch(`/applications/${a.id}`, { notes: n }); load(); } };
  const checkNow = async () => {
    setMsg("Checking...");
    const r = await post(`/alerts/run-now?student_id=${sid}`);
    setMsg(r.notifications_created ? `${r.notifications_created} new alert(s)` : "No new matching jobs right now.");
    load();
  };

  return (
    <div className="space-y-5">
      <Err msg={err} />
      <div className="card text-sm text-ink/70">
        Click <b>Apply</b> on a job and it appears under <b>Applied</b>. When something happens, press the buttons on the card to move it to Interview, Offer or Rejected.
      </div>
      <div className="card flex flex-wrap gap-2">
        <input className="input flex-1" placeholder="Job title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        <input className="input flex-1" placeholder="Company" value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} />
        <button className="btn" disabled={!form.title} onClick={add}>Add manually</button>
      </div>
      <div className="grid md:grid-cols-5 gap-3">
        {COLS.map((c) => (
          <div key={c} className="bg-ink/[0.04] rounded-2xl p-2.5 min-h-32">
            <div className="font-display font-semibold capitalize text-sm mb-2">{c} ({apps.filter((a) => a.status === c).length})</div>
            {apps.filter((a) => a.status === c).map((a) => (
              <div key={a.id} className="card text-xs mb-2 !p-3">
                <b>{a.url ? <a className="text-pilot underline" href={a.url} target="_blank" rel="noreferrer">{a.title}</a> : a.title}</b>
                <div className="text-ink/60">{a.company}</div>
                {a.applied_date && <div className="text-ink/50">applied {a.applied_date.slice(0, 10)}</div>}
                {a.notes && <div className="mt-1 italic">{a.notes}</div>}
                <div className="mt-2 flex flex-wrap gap-1">
                  {COLS.filter((s) => s !== c).map((s) => <button key={s} className="chip hover:border-pilot hover:text-pilot capitalize" onClick={() => move(a, s)}>→ {s}</button>)}
                </div>
                <div className="mt-1.5 flex gap-3"><button className="underline" onClick={() => note(a)}>notes</button>
                  <button className="underline text-alert" onClick={() => del(`/applications/${a.id}`).then(load)}>delete</button></div>
              </div>))}
          </div>))}
      </div>

      <div className="card space-y-3">
        <div className="h-section !mb-0">Job alerts</div>
        <div className="text-sm text-ink/65">Checked automatically every few hours (India and remote jobs). In-app alerts always work; Telegram/email need free keys in .env.</div>
        <div className="flex flex-wrap gap-2">
          <input className="input flex-1" placeholder="e.g. python developer" value={q} onChange={(e) => setQ(e.target.value)} />
          <button className="btn" disabled={!q} onClick={async () => { await post("/alerts", { student_id: sid, query: q }); setQ(""); load(); }}>Add alert</button>
          <button className="btn2" onClick={checkNow}>Check now</button>
        </div>
        {msg && <div className="text-sm text-ink/60">{msg}</div>}
        <div className="flex flex-wrap gap-2">{alerts.map((a) => (
          <span key={a.id} className="chip !text-sm !py-1">{a.query} <button className="ml-1 text-alert" aria-label="remove alert" onClick={() => del(`/alerts/${a.id}`).then(load)}>x</button></span>))}</div>
        <div className="space-y-3">{notes.map((n) => <Note key={n.id} n={n} onRead={(id) => post(`/notifications/${id}/read`).then(load)} />)}</div>
      </div>
    </div>
  );
}
