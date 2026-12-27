import { useEffect, useState } from "react";
import { get, post } from "./api";
import { T } from "./i18n";
import { Err, Icon } from "./components/Bits.jsx";
import ResumePage from "./pages/ResumePage.jsx";
import JobsPage from "./pages/JobsPage.jsx";
import TrackerPage from "./pages/TrackerPage.jsx";
import InterviewPage from "./pages/InterviewPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import ProfilesPage from "./pages/ProfilesPage.jsx";

const TABS = ["resume", "jobs", "tracker", "interview", "dashboard", "profiles"];
const SUB = {
  resume: "Upload, score and fix your resume. You approve every change.",
  jobs: "Pick a goal and see live jobs ranked by how well you match.",
  tracker: "Track applications and get alerts for new jobs.",
  interview: "Mock interviews that remember what you struggled with.",
  dashboard: "Your progress at a glance.",
  profiles: "Check your GitHub and LinkedIn against your resume.",
};

function Logo() {
  return (
    <div className="flex items-center gap-2 font-display font-bold text-lg">
      <span className="grid place-items-center w-8 h-8 rounded-lg bg-pilot">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M22 2 11 13 M22 2l-7 20-4-9-9-4z" /></svg>
      </span>
      PlacementPilot
    </div>
  );
}

export default function App() {
  const [student, setStudent] = useState(() => JSON.parse(localStorage.getItem("pp_student") || "null"));
  const [lang, setLang] = useState(localStorage.getItem("pp_lang") || "en");
  const [resume, setResume] = useState(null);
  const [tab, setTab] = useState("resume");
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const t = T[lang];

  // After a page refresh, load the student's latest resume from the database
  useEffect(() => {
    if (!student || resume) return;
    get(`/resumes?student_id=${student.id}`)
      .then((l) => (l[0] ? get(`/resumes/${l[0].id}`) : null))
      .then((r) => r && setResume(r))
      .catch(() => {});
  }, [student]);

  const changeLang = (l) => { setLang(l); localStorage.setItem("pp_lang", l); };
  const signup = async () => {
    try {
      const s = await post("/students", { name, language: lang });
      localStorage.setItem("pp_student", JSON.stringify(s));
      setStudent(s);
    } catch (e) { setErr(e.message); }
  };
  const logout = () => { localStorage.removeItem("pp_student"); setStudent(null); setResume(null); };

  const LangSwitch = ({ dark }) => (
    <select aria-label="Language" value={lang} onChange={(e) => changeLang(e.target.value)}
      className={"rounded-lg px-2 py-1.5 text-sm w-full " + (dark ? "bg-white/10 text-white border border-white/15 [&>option]:text-ink" : "input")}>
      <option value="en">English</option><option value="hi">हिन्दी</option><option value="hinglish">Hinglish</option>
    </select>
  );

  if (!student) {
    return (
      <div className="min-h-screen grid md:grid-cols-2">
        <section className="relative overflow-hidden bg-night text-white p-8 md:p-14 flex flex-col justify-between min-h-[320px]">
          <svg className="absolute inset-0 w-full h-full opacity-30" viewBox="0 0 500 600" preserveAspectRatio="none" aria-hidden="true">
            <path d="M-20 520 C 120 380, 200 560, 300 360 S 460 140, 540 60" fill="none" stroke="#2f5bff" strokeWidth="2" strokeDasharray="6 10" />
            <circle cx="300" cy="360" r="6" fill="#2f5bff" />
          </svg>
          <div className="relative"><Logo /></div>
          <div className="relative">
            <h1 className="font-display text-4xl md:text-5xl font-bold leading-[1.1]">Know what to fix before the recruiter does.</h1>
            <p className="mt-5 text-white/70 max-w-md leading-relaxed">
              Upload your resume, see your ATS score, fix it with your approval, then practise interviews with an assistant that remembers your weak topics.
            </p>
          </div>
          <div className="relative text-sm text-white/50">Free and local. Your data stays on your laptop.</div>
        </section>
        <section className="grid place-items-center p-6">
          <div className="card w-full max-w-sm space-y-4 !p-7">
            <h2 className="font-display text-xl font-semibold">Create your profile</h2>
            <LangSwitch />
            <input className="input" placeholder={t.welcome} value={name} onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && name.trim() && signup()} />
            <button className="btn w-full" disabled={!name.trim()} onClick={signup}>{t.go}</button>
            <Err msg={err} />
          </div>
        </section>
      </div>
    );
  }

  const ctx = { student, lang, t, resume, setResume };
  return (
    <div className="min-h-screen md:flex">
      <aside className="bg-night text-white md:w-64 md:h-screen md:sticky md:top-0 flex md:flex-col gap-1 p-3 md:p-5 overflow-x-auto">
        <div className="hidden md:block mb-6"><Logo /></div>
        <nav className="flex md:flex-col gap-1 flex-1">
          {TABS.map((k) => (
            <button key={k} onClick={() => setTab(k)} aria-current={tab === k ? "page" : undefined}
              className={"flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-semibold whitespace-nowrap transition " +
                (tab === k ? "bg-pilot text-white" : "text-white/65 hover:bg-white/10 hover:text-white")}>
              <Icon name={k} />{t[k]}
            </button>
          ))}
        </nav>
        <div className="hidden md:block space-y-3 pt-4 border-t border-white/10">
          <LangSwitch dark />
          <div className="flex items-center justify-between text-sm">
            <span className="text-white/80 truncate">{student.name}</span>
            <button className="text-white/50 hover:text-white underline" onClick={logout}>Switch</button>
          </div>
        </div>
      </aside>
      <main className="flex-1 p-4 md:p-10 max-w-5xl w-full">
        <div className="md:hidden mb-4 flex gap-2 items-center"><div className="flex-1"><LangSwitch /></div></div>
        <h2 className="font-display text-2xl md:text-3xl font-bold">{t[tab]}</h2>
        <p className="text-ink/60 mt-1 mb-6">{SUB[tab]}</p>
        {/* Pages stay mounted (just hidden) so your inputs and results are not lost when you switch tabs.
            Tracker and Dashboard reload from the database each time you open them. */}
        <div className={tab === "resume" ? "" : "hidden"}><ResumePage {...ctx} /></div>
        <div className={tab === "jobs" ? "" : "hidden"}><JobsPage {...ctx} /></div>
        {tab === "tracker" && <TrackerPage {...ctx} />}
        <div className={tab === "interview" ? "" : "hidden"}><InterviewPage {...ctx} /></div>
        {tab === "dashboard" && <DashboardPage {...ctx} />}
        <div className={tab === "profiles" ? "" : "hidden"}><ProfilesPage {...ctx} /></div>
      </main>
    </div>
  );
}
