import { useState } from "react";
import { get, post } from "../api";
import { ChangesReview, Err, JobCard, Warn } from "../components/Bits.jsx";
import usePersisted from "../usePersisted";

const GOALS = [["software_dev", "Software Dev"], ["data_analyst", "Data Analyst"], ["ml_engineer", "ML Engineer"],
  ["core", "Core / Non-IT"], ["internship", "Internship"], ["higher_studies", "Higher Studies"], ["custom", "Custom"]];

export default function JobsPage({ student, lang, t, resume }) {
  // Everything here is saved in the browser, so switching tabs or refreshing keeps your results
  const [st, setSt] = usePersisted(`pp_jobs_${student.id}`, { goal: "software_dev", custom: "", run: null, jobs: [], links: [], road: null });
  const set = (p) => setSt((s) => ({ ...s, ...p }));
  const { goal, custom, run, jobs, links, road } = st;
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  if (!resume) return <div className="card">Upload a resume first (Resume tab).</div>;

  const recommend = async () => {
    setBusy(true); setErr("");
    try {
      const r = await post("/pipeline/start", { student_id: student.id, resume_id: resume.resume_id, goal, custom_query: custom, language: lang });
      const l = (await get(`/jobs/search?q=${encodeURIComponent(custom || goal.replace("_", " "))}`)).links;
      set({ run: r, jobs: r.status === "done" ? r.jobs : [], links: l, road: null });
    } catch (x) { setErr(x.message); }
    setBusy(false);
  };
  const decide = async (ids, edits) => {
    setBusy(true);
    try { const r = await post(`/pipeline/${run.thread_id}/decision`, { approved_ids: ids, edits }); set({ run: r, jobs: r.jobs }); }
    catch (x) { setErr(x.message); }
    setBusy(false);
  };
  const save = (j) => post("/applications", { student_id: student.id, title: j.title, company: j.company, url: j.url })
    .then(() => setMsg("Saved to your Tracker.")).catch((x) => setErr(x.message));
  // Clicking Apply opens the job and records it as "Applied" in the Tracker
  const applied = (j) => post("/applications", { student_id: student.id, title: j.title, company: j.company, url: j.url, status: "applied" })
    .then(() => setMsg(`Marked "${j.title}" as Applied. Update it later in the Tracker (Interview, Offer, Rejected).`)).catch(() => {});
  const roadmap = async () => {
    const miss = [...new Set([...(run?.missing_goal_skills || []), ...jobs.slice(0, 5).flatMap((j) => j.missing_skills || [])])];
    try { set({ road: await post("/roadmap", { student_id: student.id, missing_skills: miss }) }); } catch (x) { setErr(x.message); }
  };

  return (
    <div className="space-y-5">
      <div className="card space-y-3">
        <div className="h-section !mb-0">Career goal</div>
        <div className="flex flex-wrap gap-2">
          {GOALS.map(([k, l]) => <button key={k} className={goal === k ? "btn" : "btn2"} onClick={() => set({ goal: k })}>{l}</button>)}
        </div>
        {goal === "custom" && <input className="input" placeholder="e.g. backend developer" value={custom} onChange={(e) => set({ custom: e.target.value })} />}
        <button className="btn" disabled={busy} onClick={recommend}>{busy ? "Working..." : "Recommend jobs"}</button>
        <Err msg={err} />
      </div>

      {run?.status === "awaiting_approval" && (
        <div className="card space-y-3">
          <div className="font-display font-semibold text-signal">Your resume covers only {Math.round(run.goal_coverage * 100)}% of the skills usually needed for this goal.</div>
          <div className="text-sm">Missing: {run.missing_goal_skills.map((s) => <span key={s} className="chip !border-signal/40 !bg-signal/10 text-signal">{s}</span>)}</div>
          <div className="text-sm text-ink/70">We can suggest wording fixes (we never invent skills). Approve some, or keep your resume and see jobs that match it as it is.</div>
          <ChangesReview changes={run.changes} t={t} onApply={decide} onSkip={() => decide([], {})} />
        </div>
      )}
      {run && <Warn list={run.warnings} />}
      {run?.as_is && <div className="text-sm text-signal">Showing jobs that match your resume as it is.</div>}
      {run?.status === "done" && jobs.length === 0 && <div className="card text-sm">No jobs found right now. Try the search links below.</div>}
      {msg && <div className="text-sm text-go font-semibold">{msg}</div>}
      <div className="grid md:grid-cols-2 gap-4">{jobs.map((j) => <JobCard key={j.id} j={j} onSave={save} onApply={applied} />)}</div>
      {links.length > 0 && (
        <div className="card text-sm flex flex-wrap items-center gap-2">
          <b className="mr-1">Search on other sites:</b>
          {links.map((l) => <a key={l.site} className="btn2" href={l.url} target="_blank" rel="noreferrer">{l.site}</a>)}
          <div className="w-full text-ink/55">These open the site's own search page. Link patterns may change.</div>
        </div>)}
      {jobs.length > 0 && <button className="btn" onClick={roadmap}>Build skill-gap roadmap</button>}
      {road && (
        <div className="space-y-3">
          <div className="text-sm text-signal">{road.note}</div>
          {road.steps.map((s) => (
            <div key={s.skill} className="card text-sm">
              <div className="font-display font-semibold">Step {s.step}: {s.skill}</div>
              <p className="text-ink/80 my-1.5">{s.notes}</p>
              {s.courses.map((c, i) => <div key={i}>- {c.url ? <a className="underline text-pilot" href={c.url} target="_blank" rel="noreferrer">{c.title}</a> : c.title} <span className="text-ink/50">({c.provider}){c.verify ? " - please verify" : ""}</span></div>)}
            </div>))}
        </div>)}
    </div>
  );
}
