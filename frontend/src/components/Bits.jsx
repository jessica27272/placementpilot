import { useState } from "react";

const ICONS = {
  resume: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M16 13H8 M16 17H8 M10 9H8",
  jobs: "M20 7H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2z M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16",
  tracker: "M3 3h18v18H3z M8 7v10 M12 7v6 M16 7v8",
  interview: "M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z M19 10v2a7 7 0 0 1-14 0v-2 M12 19v4 M8 23h8",
  dashboard: "M18 20V10 M12 20V4 M6 20v-6",
  profiles: "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2 M12 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
};

export function Icon({ name, size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICONS[name]} /></svg>
  );
}

// Circular ATS gauge: colour changes with the score
export function ScoreRing({ score, size = 150 }) {
  const r = 52, c = 2 * Math.PI * r;
  const col = score < 50 ? "#d92d20" : score < 75 ? "#e08a00" : "#12b76a";
  return (
    <svg width={size} height={size} viewBox="0 0 120 120" role="img" aria-label={`ATS score ${score} out of 100`}>
      <circle cx="60" cy="60" r={r} fill="none" stroke="#0e172614" strokeWidth="10" />
      <circle cx="60" cy="60" r={r} fill="none" stroke={col} strokeWidth="10" strokeLinecap="round"
        strokeDasharray={c} strokeDashoffset={c * (1 - score / 100)} transform="rotate(-90 60 60)"
        style={{ transition: "stroke-dashoffset .9s ease" }} />
      <text x="60" y="67" textAnchor="middle" fontSize="32" fontWeight="700" fill="#0e1726" fontFamily="Sora, sans-serif">{score}</text>
    </svg>
  );
}

export function Severity({ level }) {
  const m = { high: "bg-alert/10 text-alert", medium: "bg-signal/10 text-signal", low: "bg-ink/5 text-ink/70" };
  return <span className={"text-xs font-bold px-2 py-0.5 rounded-md mr-2 " + (m[level] || m.low)}>{level}</span>;
}

// Timeline of which agent did what (from the LangGraph state log)
export function AgentLog({ log = [] }) {
  if (!log.length) return null;
  return (
    <div className="card">
      <div className="h-section">Agent activity</div>
      <ol className="border-l-2 border-pilot/20 ml-1.5 space-y-2">
        {log.map((l, i) => (
          <li key={i} className="pl-4 relative text-sm">
            <span className="absolute -left-[7px] top-1.5 w-3 h-3 rounded-full bg-pilot ring-4 ring-white" />
            <span className="text-ink/45 text-xs mr-2">{l.ts}</span>
            <b className="text-pilot">{l.agent}</b> <span className="text-ink/80">{l.msg}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function Err({ msg }) {
  return msg ? <div role="alert" className="bg-alert/10 border border-alert/30 text-alert rounded-xl p-3 text-sm my-2">{msg}</div> : null;
}

export function Warn({ list = [] }) {
  return list.filter(Boolean).map((w, i) => (
    <div key={i} className="bg-signal/10 border border-signal/30 text-signal rounded-xl p-3 text-sm my-2">{w}</div>
  ));
}

// Human-in-the-loop review: tick what you want, edit the text, nothing changes until you click Apply.
export function ChangesReview({ changes, onApply, onSkip, t }) {
  const [on, setOn] = useState({});
  const [edits, setEdits] = useState({});
  if (!changes.length)
    return <div className="flex items-center gap-3 text-sm">No safe changes to suggest.<button className="btn2" onClick={onSkip}>{t.skip}</button></div>;
  return (
    <div className="space-y-3">
      {changes.map((c) => (
        <label key={c.id} className={"block rounded-xl border p-4 cursor-pointer transition " + (on[c.id] ? "border-pilot bg-pilot/[0.04]" : "border-ink/10 bg-white")}>
          <div className="flex gap-3 items-start">
            <input type="checkbox" className="mt-1 w-4 h-4 accent-[#2f5bff]" checked={!!on[c.id]}
              onChange={(e) => setOn({ ...on, [c.id]: e.target.checked })} />
            <div className="flex-1 text-sm">
              <div className="text-xs text-ink/55 mb-1.5">{c.section} - {c.reason}</div>
              <div className="leading-7">{c.diff.map(([op, txt], i) => (
                <span key={i} className={"mr-1 " + (op === "del" ? "bg-alert/10 text-alert line-through px-1 rounded" : op === "add" ? "bg-go/15 px-1 rounded font-medium" : "")}>{txt}</span>
              ))}</div>
              {c.needs_info && <div className="text-signal mt-2 text-xs">{c.needs_info}</div>}
              <textarea className="input mt-2" rows={2} defaultValue={c.after} onClick={(e) => e.stopPropagation()}
                onChange={(e) => setEdits({ ...edits, [c.id]: e.target.value })} />
            </div>
          </div>
        </label>
      ))}
      <div className="flex flex-wrap gap-2">
        <button className="btn" onClick={() => onApply(Object.keys(on).filter((k) => on[k]), edits)}>{t.apply}</button>
        <button className="btn2" onClick={onSkip}>{t.skip}</button>
      </div>
    </div>
  );
}

export function JobCard({ j, onSave, onApply }) {
  const pct = j.match_pct;
  const tone = pct >= 65 ? "bg-go/15 text-[#067647]" : pct >= 40 ? "bg-signal/10 text-signal" : "bg-ink/5 text-ink/70";
  return (
    <div className="card flex flex-col text-sm">
      <div className="flex justify-between gap-3">
        <div className="min-w-0">
          <div className="font-display font-semibold leading-snug">{j.title}</div>
          <div className="text-ink/60 mt-0.5">{j.company} · {j.location || "n/a"}</div>
          <div className="text-xs text-ink/40 mt-0.5">via {j.source}</div>
        </div>
        {pct !== undefined && <div className={"h-fit shrink-0 rounded-lg px-2.5 py-1 font-display font-bold " + tone}>{pct}%</div>}
      </div>
      <div className="mt-3 flex-1">
        {(j.matching_skills || []).map((s) => <span key={s} className="chip !border-go/40 !bg-go/10">{s}</span>)}
        {(j.missing_skills || []).map((s) => <span key={s} className="chip !border-signal/40 !bg-signal/10 text-signal">missing: {s}</span>)}
      </div>
      <div className="mt-3 flex gap-2">
        <a className="btn" href={j.url} target="_blank" rel="noreferrer" onClick={() => onApply && onApply(j)}>Apply</a>
        <button className="btn2" onClick={() => onSave(j)}>Save to tracker</button>
      </div>
    </div>
  );
}
