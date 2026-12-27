import { useEffect, useState } from "react";
import { get, post, upload, BASE } from "../api";
import { ChangesReview, Err, ScoreRing, Severity, Warn } from "../components/Bits.jsx";

const EXAMPLES = [
  "Add skills: Docker, Git",
  "Add project: Placement Bot - helps students practise interviews using React and FastAPI",
  "Add certification: Google Data Analytics (Coursera)",
  "Summary: Final-year CS student interested in AI and backend development",
  "Rewrite the first bullet of my first project to focus on the backend",
];

export default function ResumePage({ student, lang, t, resume, setResume }) {
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  const [versions, setVersions] = useState([]);
  const [instr, setInstr] = useState("");
  const [changes, setChanges] = useState(null);
  const [note, setNote] = useState("");
  const [warn, setWarn] = useState("");
  const [msg, setMsg] = useState("");
  const [jd, setJd] = useState("");
  const [kw, setKw] = useState(null);
  const [template, setTemplate] = useState("fresher");
  const [pages, setPages] = useState(2);
  const [style, setStyle] = useState("template");
  const [showPrev, setShowPrev] = useState(false);
  const [info, setInfo] = useState(null);
  const [bump, setBump] = useState(0);
  const rid = resume?.resume_id;

  useEffect(() => { if (rid) get(`/resumes?student_id=${student.id}`).then(setVersions).catch(() => {}); }, [rid]);
  useEffect(() => {
    if (!rid || !showPrev) return;
    get(`/resumes/${rid}/pages?template=${template}&pages=${pages}&style=${style}`).then(setInfo).catch(() => setInfo(null));
  }, [rid, showPrev, template, pages, style, bump]);

  const wrap = async (name, fn) => { setErr(""); setBusy(name); try { await fn(); } catch (x) { setErr(x.message); } setBusy(""); };

  const sendFile = (f) => f && wrap("upload", async () => {
    setChanges(null); setKw(null); setMsg(""); setShowPrev(false);
    const form = new FormData();
    form.append("student_id", student.id); form.append("language", lang); form.append("file", f);
    setResume(await upload("/resumes/upload", form));
  });
  const suggest = () => wrap("suggest", async () => {
    const r = await post(`/resumes/${rid}/suggest`, { language: lang });
    setChanges(r.changes); setNote(r.changes.length ? "" : "No weak bullets to fix."); setWarn(r.warning || ""); setMsg("");
  });
  const instruct = () => wrap("instruct", async () => {
    const r = await post(`/resumes/${rid}/instruct`, { instruction: instr, language: lang });
    setChanges(r.changes); setNote(r.note || ""); setWarn(r.warning || ""); setMsg("");
  });
  const apply = (ids, edits) => wrap("apply", async () => {
    const r = await post(`/resumes/${rid}/apply`, { changes, approved_ids: ids, edits });
    setResume(r); setChanges(null); setInstr(""); setNote(""); setBump((b) => b + 1);
    setMsg(`Saved as version ${r.version} (ATS ${r.ats.score}). Want more changes? Tell me below.`);
  });
  const keywords = () => wrap("kw", async () => setKw(await post(`/resumes/${rid}/keywords`, { jd })));
  const switchVersion = (id) => wrap("ver", async () => { setResume(await get(`/resumes/${id}`)); setChanges(null); setMsg(""); });

  const q = `template=${template}&pages=${pages}`;
  return (
    <div className="space-y-5">
      <label className="block rounded-2xl border-2 border-dashed border-ink/20 bg-white p-8 text-center cursor-pointer transition hover:border-pilot hover:bg-pilot/[0.03]"
        onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); sendFile(e.dataTransfer.files[0]); }}>
        <div className="font-display font-semibold text-lg">{busy === "upload" ? "Reading your resume..." : t.upload}</div>
        <div className="text-sm text-ink/55 mt-1">Drop a file or click. PDF, DOCX, TXT, MD, HTML or a scanned image. Upload a <b>.docx</b> to keep your exact look.</div>
        <input type="file" className="sr-only" accept=".pdf,.docx,.txt,.md,.html,.htm,.png,.jpg,.jpeg" onChange={(e) => sendFile(e.target.files[0])} />
      </label>
      <Err msg={err} />

      {resume && (<>
        <Warn list={resume.warnings} />
        {versions.length > 1 && (
          <div className="flex items-center gap-2 text-sm">
            <span className="text-ink/60">Version</span>
            <select className="input !w-auto" value={rid} onChange={(e) => switchVersion(e.target.value)}>
              {versions.map((v) => <option key={v.id} value={v.id}>v{v.version} · ATS {v.ats_score}</option>)}
            </select>
          </div>)}

        <div className="grid md:grid-cols-[220px_1fr] gap-5">
          <div className="card grid place-items-center text-center">
            <ScoreRing score={resume.ats.score} />
            <div className="text-sm text-ink/60 mt-2">ATS score · version {resume.version}</div>
          </div>
          <div className="card text-sm space-y-2.5">
            <div className="h-section">Score breakdown</div>
            {Object.entries(resume.ats.breakdown).map(([k, v]) => (
              <div key={k} className="flex items-center gap-3">
                <span className="w-36 text-ink/75">{k}</span>
                <div className="flex-1 h-2 bg-ink/[0.07] rounded-full overflow-hidden"><div className="h-2 bg-pilot rounded-full" style={{ width: `${(v.score / v.max) * 100}%` }} /></div>
                <span className="w-12 text-right tabular-nums text-ink/70">{v.score}/{v.max}</span>
              </div>))}
          </div>
        </div>

        <div className="card text-sm">
          <div className="h-section">What is wrong</div>
          <ul className="space-y-1.5">{resume.ats.issues.map((i, k) => <li key={k}><Severity level={i.severity} />{i.message}</li>)}</ul>
          {resume.weak_bullets.length > 0 && (<>
            <div className="h-section mt-5">Weak bullets ({resume.weak_bullets.length})</div>
            <ul className="space-y-2">{resume.weak_bullets.slice(0, 6).map((w, k) => (
              <li key={k} className="border-l-2 border-signal pl-3"><i>"{w.text}"</i><div className="text-ink/60">{w.problems.join("; ")}</div></li>))}</ul>
          </>)}
        </div>

        <div className="card space-y-3">
          <div className="h-section !mb-0">Change your resume</div>
          <p className="text-sm text-ink/60">Tell the assistant what to add or change, as many times as you like. It only uses facts you give it, and nothing is saved until you approve.</p>
          <textarea className="input" rows={3} value={instr} onChange={(e) => setInstr(e.target.value)}
            placeholder="e.g. Add project: Placement Bot - helps students practise interviews using React and FastAPI" />
          <div className="flex flex-wrap gap-1">{EXAMPLES.map((e) => <button key={e} className="chip hover:border-pilot hover:text-pilot text-left" onClick={() => setInstr(e)}>{e}</button>)}</div>
          <div className="flex flex-wrap gap-2">
            <button className="btn" disabled={!instr.trim() || busy} onClick={instruct}>{busy === "instruct" ? "Thinking..." : "Suggest changes"}</button>
            <button className="btn2" disabled={busy} onClick={suggest}>{busy === "suggest" ? "Thinking..." : "Fix weak bullets automatically"}</button>
          </div>
          {msg && <div className="text-sm font-semibold text-go">{msg}</div>}
          <Warn list={[warn]} />
          {note && <div className="text-sm text-signal">{note}</div>}
          {changes?.length > 0 && <ChangesReview changes={changes} t={t} onApply={apply} onSkip={() => setChanges(null)} />}
        </div>

        <div className="card space-y-3">
          <div className="h-section !mb-0">Match a job description</div>
          <textarea className="input" rows={4} placeholder="Paste a job description..." value={jd} onChange={(e) => setJd(e.target.value)} />
          <button className="btn" disabled={!jd.trim() || busy} onClick={keywords}>Compare keywords</button>
          {kw && <div className="text-sm space-y-2">
            <div><span className="text-ink/60 mr-2">You have</span>{kw.matched_skills.map((s) => <span key={s} className="chip !border-go/40 !bg-go/10">{s}</span>)}</div>
            <div><span className="text-ink/60 mr-2">Missing</span>{kw.missing_skills.map((s) => <span key={s} className="chip !border-signal/40 !bg-signal/10 text-signal">{s}</span>)}</div>
            {kw.suggestions.slice(0, 4).map((s) => <div key={s.keyword} className="text-ink/70"><b>{s.keyword}</b>: {s.where}</div>)}
            <div className="text-signal">{kw.note}</div></div>}
        </div>

        <div className="card space-y-3">
          <div className="h-section !mb-0">Preview and download</div>
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <select className="input !w-auto" value={template} onChange={(e) => setTemplate(e.target.value)} disabled={style === "original"}>
              <option value="fresher">Fresher</option><option value="tech">Tech</option>
              <option value="internship">Internship</option><option value="ats_plain">ATS-plain</option>
            </select>
            <div className="flex rounded-xl border border-ink/15 overflow-hidden">
              {[1, 2].map((n) => <button key={n} className={"px-3 py-1.5 font-semibold " + (pages === n ? "bg-pilot text-white" : "bg-white")} onClick={() => setPages(n)}>{n} page{n > 1 ? "s" : ""}</button>)}
            </div>
            {resume.has_original_docx && (
              <label className="flex items-center gap-2"><input type="checkbox" checked={style === "original"} onChange={(e) => setStyle(e.target.checked ? "original" : "template")} />
                Keep my original Word look</label>)}
          </div>
          <div className="flex flex-wrap gap-2">
            {style !== "original" && <button className="btn2" onClick={() => { setShowPrev(!showPrev); setBump((b) => b + 1); }}>{showPrev ? "Hide preview" : "Preview resume"}</button>}
            <a className="btn" href={`${BASE}/resumes/${rid}/export?${q}&format=docx&style=${style}`}>Download DOCX</a>
            {style !== "original" && <a className="btn2" href={`${BASE}/resumes/${rid}/export?${q}&format=pdf`}>Download PDF</a>}
          </div>
          {info && showPrev && (
            <div className={"text-sm " + (info.pages && info.pages > pages ? "text-signal" : "text-ink/60")}>
              {info.pages ? `This layout is ${info.pages} page${info.pages > 1 ? "s" : ""}.` : ""}
              {info.pages > pages ? ` Too long for ${pages} page(s): tell me to shorten or remove something above.` : ""}
            </div>)}
          {style === "original" && <div className="text-sm text-ink/60">Your own Word file is edited in place (same fonts, layout and links). Items that cannot be placed are listed after you download:</div>}
          {info?.notes?.map((n, i) => <div key={i} className="text-sm text-signal">- {n}</div>)}
          {!resume.has_original_docx && <div className="text-xs text-ink/50">Tip: want your exact original design? Upload your resume as a .docx file. PDF layouts cannot be copied exactly, so PDFs use the templates above (links stay clickable).</div>}
          {showPrev && style !== "original" && (
            <iframe title="Resume preview" className="w-full h-[820px] rounded-xl border border-ink/15 bg-white" src={`${BASE}/resumes/${rid}/preview?${q}&v=${bump}`} />)}
        </div>
      </>)}
    </div>
  );
}
