import { useEffect, useRef, useState } from "react";
import { get, post } from "../api";
import { Err, Warn } from "../components/Bits.jsx";
import usePersisted from "../usePersisted";
import { SPEECH_LANG } from "../i18n";

const MODES = ["technical", "resume", "hr", "behavioral", "coding"];
const LABEL = { resume: "from my resume" };
const MIC_ERR = {
  "not-allowed": "Microphone is blocked. Click the lock icon in the address bar and allow Microphone. On Mac also open System Settings > Privacy & Security > Microphone and switch ON your browser.",
  "service-not-allowed": "Speech service is blocked. Use Google Chrome (not Brave/Firefox) and allow the microphone.",
  "no-speech": "I heard nothing. Speak closer to the mic and press Speak again.",
  "audio-capture": "No microphone found, or another app is using it.",
  network: "Chrome's speech service needs internet (it uses Google's servers). Check your connection or VPN.",
};

export default function InterviewPage({ student, lang, t, resume }) {
  // saved in the browser: switching tabs or refreshing keeps your running interview
  const [st, setSt] = usePersisted(`pp_interview_${student.id}`, { mode: "technical", company: "", jd: "", sess: null, q: null, answer: "", result: null, done: null });
  const set = (p) => setSt((s) => ({ ...s, ...p }));
  const { mode, company, jd, sess, q, answer, result, done } = st;
  const [companies, setCompanies] = useState([]);
  const [err, setErr] = useState("");
  const [listening, setListening] = useState(false);
  const [autoRead, setAutoRead] = useState(true);
  const rec = useRef(null);

  useEffect(() => { get("/interview/companies").then((r) => setCompanies(r.companies)).catch(() => {}); }, []);

  // ---- voice: browser Web Speech API (free). Chrome/Edge work best. ----
  const speak = (text) => {
    if (!("speechSynthesis" in window) || !text) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = SPEECH_LANG[lang];
    window.speechSynthesis.speak(u);
  };
  const toggleMic = () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { setErr("This browser has no speech recognition. Use Google Chrome or Edge (Brave, Firefox and Arc do not work)."); return; }
    if (listening) { rec.current?.stop(); return; }
    window.speechSynthesis?.cancel(); // the question being read aloud would block the mic
    const base = answer ? answer + " " : "";
    const r = new SR();
    r.lang = SPEECH_LANG[lang]; r.interimResults = true; r.continuous = true;
    r.onresult = (e) => {
      let fin = "", tmp = "";
      for (let i = 0; i < e.results.length; i++) { const tr = e.results[i][0].transcript; if (e.results[i].isFinal) fin += tr + " "; else tmp += tr; }
      set({ answer: (base + fin + tmp).trim() });
    };
    r.onerror = (e) => { setListening(false); setErr(MIC_ERR[e.error] || `Speech error: ${e.error}`); };
    r.onend = () => setListening(false);
    try { r.start(); rec.current = r; setListening(true); setErr(""); }
    catch (x) { setErr("Could not start the microphone: " + x.message); }
  };

  const start = async () => {
    setErr("");
    try {
      const r = await post("/interview/start", { student_id: student.id, mode, company, jd, language: lang, resume_id: resume?.resume_id });
      set({ sess: r, q: r.question, answer: "", result: null, done: null });
      if (autoRead && r.question) speak(r.question.question);
    } catch (x) { setErr(x.message); }
  };
  const submit = async () => {
    window.speechSynthesis?.cancel(); rec.current?.stop();
    try { set({ result: await post(`/interview/${sess.session_id}/answer`, { question_id: q.id, answer }) }); } catch (x) { setErr(x.message); }
  };
  const next = () => { set({ q: result.next_question, result: null, answer: "" }); if (autoRead) speak(result.next_question?.question); };
  const finish = async () => {
    try { set({ done: await post(`/interview/${sess.session_id}/finish`), sess: null, q: null, result: null, answer: "" }); } catch (x) { setErr(x.message); }
  };
  const reset = () => set({ sess: null, q: null, result: null, answer: "" });

  if (!sess) return (
    <div className="card space-y-4">
      {done && <div className="text-go font-semibold">Session finished. Average score {done.avg_score}/10 over {done.questions} questions.</div>}
      <div className="flex flex-wrap gap-2">{MODES.map((m) => (
        <button key={m} className={mode === m ? "btn" : "btn2"} disabled={m === "resume" && !resume} onClick={() => set({ mode: m })}>{LABEL[m] || m}</button>))}</div>
      {mode === "resume" && <div className="text-sm text-ink/60">Questions about your own projects, tech choices and listed skills.</div>}
      {!resume && <div className="text-sm text-signal">Upload a resume (Resume tab) to unlock "from my resume".</div>}
      <select className="input" value={company} onChange={(e) => set({ company: e.target.value })}>
        <option value="">Any company (core subjects)</option>{companies.map((c) => <option key={c}>{c}</option>)}
      </select>
      <textarea className="input" rows={3} placeholder="Optional: paste a job description to focus the questions" value={jd} onChange={(e) => set({ jd: e.target.value })} />
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={autoRead} onChange={(e) => setAutoRead(e.target.checked)} /> Read questions aloud</label>
      <button className="btn" onClick={start}>{t.start}</button>
      <Err msg={err} />
    </div>
  );

  return (
    <div className="space-y-4">
      {sess.memory_used?.length > 0 && (
        <div className="card text-sm !border-signal/40 !bg-signal/[0.04]">
          <b>I remember you struggled with:</b> {sess.memory_used.map((m) => <span key={m.topic} className="chip !border-signal/40 text-signal">{m.topic} ({Math.round(m.confidence * 100)}%)</span>)}
          <div className="text-ink/60">I am asking about these first.</div>
        </div>)}
      <Warn list={[sess.warning]} />
      {q ? (
        <div className="card space-y-3">
          <div className="text-xs text-ink/55">{q.topic} · {q.difficulty} · from {q.source}</div>
          <div className="font-display text-xl font-semibold leading-snug">{q.question}</div>
          <button className="btn2" onClick={() => speak(q.question)}>{t.listen}</button>
          {!result && (<>
            <textarea className="input" rows={5} value={answer} onChange={(e) => set({ answer: e.target.value })} placeholder="Type or speak your answer..." />
            <div className="flex gap-2">
              <button className={listening ? "btn !bg-alert" : "btn2"} onClick={toggleMic}>{listening ? "Stop listening" : t.speak}</button>
              <button className="btn" disabled={!answer.trim()} onClick={submit}>{t.submit}</button>
            </div>
          </>)}
        </div>) : (
        <div className="card text-sm">You have covered every question available for this setup. Finish the session, or start another mode.</div>)}
      {result && (
        <div className="card text-sm space-y-2">
          <div className="grid grid-cols-4 text-center">
            {["correctness", "completeness", "clarity", "avg"].map((k) => <div key={k}><div className="font-display text-2xl font-bold text-pilot">{result.evaluation[k]}</div><div className="text-ink/60">{k === "avg" ? "overall" : k}</div></div>)}
          </div>
          <p>{result.evaluation.feedback}</p>
          {result.evaluation.missing.length > 0 && <p>Points you missed: {result.evaluation.missing.map((m) => <span key={m} className="chip">{m}</span>)}</p>}
          {result.memory && <p className={result.memory.is_weak ? "text-signal" : "text-go"}>
            Memory updated: "{result.memory.topic}" confidence {Math.round(result.memory.confidence * 100)}%{result.memory.is_weak ? " - marked as weak, I will ask again next session." : "."}
          </p>}
          <Warn list={[result.warning]} />
          <div className="flex gap-2">
            {result.next_question && <button className="btn" onClick={next}>{t.next}</button>}
            {!result.next_question && <span className="text-ink/60 self-center">No more new questions for this setup.</span>}
            <button className="btn2" onClick={finish}>Finish session</button>
          </div>
        </div>)}
      {!result && <button className="text-xs underline text-ink/50" onClick={reset}>Start over (discard this session screen)</button>}
      <Err msg={err} />
    </div>
  );
}
