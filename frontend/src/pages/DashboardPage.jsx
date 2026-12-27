import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { get } from "../api";
import { Err } from "../components/Bits.jsx";

function Panel({ title, empty, children }) {
  return <div className="card"><b>{title}</b><div className="h-56 mt-2">{empty ? <div className="text-sm text-ink/60">No data yet.</div> : children}</div></div>;
}

export default function DashboardPage({ student }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { get(`/dashboard/${student.id}`).then(setD).catch((x) => setErr(x.message)); }, []);
  if (err) return <Err msg={err} />;
  if (!d) return <div>Loading...</div>;
  return (
    <div className="grid md:grid-cols-2 gap-4">
      <Panel title="Weak topics (confidence %, lower = weaker)" empty={!d.weak_topics.length}>
        <ResponsiveContainer><BarChart data={d.weak_topics} layout="vertical" margin={{ left: 40 }}>
          <CartesianGrid strokeDasharray="3 3" /><XAxis type="number" domain={[0, 100]} /><YAxis type="category" dataKey="topic" width={140} fontSize={11} />
          <Tooltip /><Bar dataKey="confidence" fill="#d9822b" /></BarChart></ResponsiveContainer>
      </Panel>
      <Panel title="Interview score per session (/10)" empty={!d.session_scores.length}>
        <ResponsiveContainer><LineChart data={d.session_scores}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="session" /><YAxis domain={[0, 10]} />
          <Tooltip /><Line dataKey="score" stroke="#0b7a75" strokeWidth={2} /></LineChart></ResponsiveContainer>
      </Panel>
      <Panel title="ATS score by resume version" empty={!d.ats_history.length}>
        <ResponsiveContainer><LineChart data={d.ats_history}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="version" fontSize={11} /><YAxis domain={[0, 100]} />
          <Tooltip /><Line dataKey="score" stroke="#12263a" strokeWidth={2} /></LineChart></ResponsiveContainer>
      </Panel>
      <Panel title="Application funnel" empty={!d.funnel.some((f) => f.count)}>
        <ResponsiveContainer><BarChart data={d.funnel}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="status" /><YAxis allowDecimals={false} />
          <Tooltip /><Bar dataKey="count" fill="#0b7a75" /></BarChart></ResponsiveContainer>
      </Panel>
    </div>
  );
}
