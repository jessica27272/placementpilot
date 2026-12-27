import { useState } from "react";
import { post } from "../api";
import { Err, Warn } from "../components/Bits.jsx";
import usePersisted from "../usePersisted";

function Chips({ label, list, tone }) {
  if (!list?.length) return null;
  return <div><div className="text-sm font-semibold mb-1">{label}</div>{list.map((s) => <span key={s} className={"chip " + tone}>{s}</span>)}</div>;
}

export default function ProfilesPage({ student, lang, resume }) {
  const [st, setSt] = usePersisted(`pp_profiles_${student.id}`, { user: "", gh: null, text: "", li: null });
  const set = (p) => setSt((s) => ({ ...s, ...p }));
  const { user, gh, text, li } = st;
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  const rid = resume?.resume_id;
  const run = async (name, fn) => { setErr(""); setBusy(name); try { await fn(); } catch (x) { setErr(x.message); } setBusy(""); };

  return (
    <div className="space-y-5">
      <Err msg={err} />
      <div className="card space-y-3">
        <div className="h-section !mb-0">GitHub analyzer <span className="text-sm font-normal text-ink/55">(public data only)</span></div>
        <div className="flex gap-2"><input className="input" placeholder="username or profile link" value={user} onChange={(e) => set({ user: e.target.value })} />
          <button className="btn" disabled={!user || busy} onClick={() => run("gh", async () => set({ gh: await post("/profile/github", { username: user, resume_id: rid }) }))}>{busy === "gh" ? "Checking..." : "Analyze"}</button></div>
        {gh?.error && <Err msg={gh.error} />}
        {gh && !gh.error && (
          <div className="space-y-3 text-sm">
            <div className="grid grid-cols-3 gap-3 text-center">
              {[["Repos", gh.profile.public_repos], ["Stars", gh.stars], ["Followers", gh.profile.followers]].map(([k, v]) => (
                <div key={k} className="rounded-xl bg-ink/[0.04] p-3"><div className="font-display text-xl font-bold">{v ?? 0}</div><div className="text-ink/60">{k}</div></div>))}
            </div>
            <Chips label="Top languages" list={gh.top_languages.map(([l, n]) => `${l} (${n})`)} tone="!border-pilot/40" />
            {gh.improvements.length > 0 && <ul className="list-disc ml-5 space-y-1">{gh.improvements.map((i, k) => <li key={k}>{i}</li>)}</ul>}
            <Chips label="On GitHub but not on your resume" list={gh.consistency.on_github_not_on_resume} tone="!border-signal/40 !bg-signal/10" />
            <Chips label="On your resume but no repos in this language" list={gh.consistency.on_resume_not_on_github} tone="!border-signal/40 !bg-signal/10" />
          </div>)}
      </div>

      <div className="card space-y-3">
        <div className="h-section !mb-0">LinkedIn analyzer</div>
        <div className="text-sm text-ink/60">Paste your profile text. We never scrape LinkedIn.</div>
        <textarea className="input" rows={6} value={text} onChange={(e) => set({ text: e.target.value })} placeholder="Copy your About, Experience and Skills text here..." />
        <button className="btn" disabled={!text.trim() || busy} onClick={() => run("li", async () => set({ li: await post("/profile/linkedin", { text, resume_id: rid, language: lang }) }))}>{busy === "li" ? "Analyzing..." : "Analyze"}</button>
        {li && (
          <div className="space-y-4 text-sm">
            <Warn list={[li.warning]} />
            <Chips label="On your resume but missing on LinkedIn" list={li.missing_on_linkedin} tone="!border-signal/40 !bg-signal/10" />
            <Chips label="On LinkedIn but not on your resume" list={li.only_on_linkedin} tone="!border-pilot/40" />
            {li.tips.length > 0 && (
              <div className="space-y-2">
                <div className="font-semibold">What to improve</div>
                {li.tips.map((t, k) => (
                  <div key={k} className="rounded-xl border border-ink/10 p-3"><div className="font-display font-semibold">{k + 1}. {t.title}</div><div className="text-ink/75 mt-0.5">{t.advice}</div></div>))}
              </div>)}
          </div>)}
      </div>
    </div>
  );
}
