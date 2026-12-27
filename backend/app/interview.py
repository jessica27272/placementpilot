"""Interview agent: builds a memory-aware plan, picks questions (RAG), evaluates with a rubric,
adapts difficulty, and falls back to rule-based scoring if no LLM is available."""
import random
import re

from sqlalchemy.orm import Session

from . import llm, memory, rag
from .models import InterviewSession
from .skills import find_skills

SUBJECTS = {"dbms", "os", "cn", "dsa", "oop", "hr", "behavioral", "coding"}
MODE_TYPE = {"technical": "tech", "coding": "coding", "hr": "hr", "behavioral": "behavioral", "resume": "resume"}


def resume_plan(parsed: dict) -> list[dict]:
    """Questions built from the student's OWN resume: projects, tech choices, skills."""
    def entry(n, topic, q, kw):
        return {"topic": topic, "source": "resume", "q": {"id": f"res-{n}", "topic": topic, "question": q, "keywords": kw,
                                                          "difficulty": "medium", "source": "resume"}}
    groups, n = [], 0
    for pr in parsed.get("projects", [])[:4]:
        title = pr.get("title") or "your project"
        sk = sorted(find_skills(title + " " + " ".join(pr.get("bullets", []))))
        g = []
        qs = [(f"Walk me through your project '{title}'. What problem does it solve and what was your role?", sk[:3] + ["problem", "role"])]
        if sk:
            qs.append((f"In '{title}', why did you choose {sk[0]}? What alternatives did you consider and what are the trade-offs?", [sk[0], "alternative", "trade"]))
        qs += [(f"What was the hardest bug or challenge in '{title}' and how did you solve it?", ["problem", "solution", "debug"]),
               (f"If '{title}' had 100 times more users, what would you change?", ["scale", "database", "cache", "bottleneck"])]
        for q, kw in qs:
            n += 1
            g.append(entry(n, f"project: {title}", q, kw))
        groups.append(g)
    skills = sorted(find_skills(" ".join(parsed.get("skills", []))))[:6]
    skill_q = []
    for sk in skills:
        n += 1
        skill_q.append(entry(n, f"skill: {sk}", f"You listed {sk}. Explain its core concepts and where you have actually used it.", [sk]))
    plan = [g[0] for g in groups] + skill_q  # first overview of every project, then skills
    plan += [e for g in groups for e in g[1:]]  # then deeper project questions
    return plan


def build_plan(db: Session, s: InterviewSession, parsed: dict | None = None) -> list[dict]:
    """Order of topics for this session. MEMORY comes first."""
    if s.mode == "resume":
        return resume_plan(parsed or {})
    plan = []
    if s.mode in ("technical", "coding"):
        for w in memory.top_weak_topics(db, s.student_id, 3):
            plan.append({"topic": w.topic, "source": "memory"})
        for sk in sorted(find_skills(s.jd)):
            if sk in ("dbms", "operating systems", "computer networks", "data structures", "oop", "sql"):
                plan.append({"topic": {"operating systems": "os", "computer networks": "cn",
                                       "data structures": "dsa"}.get(sk, sk), "source": "jd"})
        focus = rag.companies().get(s.company, {}).get("focus", ["dbms", "os", "cn", "dsa", "oop"])
        if s.mode == "coding":
            focus = ["coding"]
        plan += [{"topic": f, "source": "company" if s.company else "bank"} for f in focus if f in SUBJECTS - {"hr", "behavioral"}]
    else:
        plan = [{"topic": s.mode, "source": "bank"}] * 6
    return plan


def _norm(s: str) -> str:
    return re.sub(r"\W+", " ", s.lower()).strip()


def _generate(topic: str, mode: str, difficulty: str, lang: str, avoid: list[str]) -> str | None:
    """Ask the LLM for a NEW question. Passes already-asked questions, uses a high temperature
    and retries, so it cannot keep repeating itself. Returns None if it only gives repeats."""
    banned = {_norm(a) for a in avoid}
    hint = (" Do NOT repeat or rephrase any of these already-asked questions: " + " | ".join(avoid[-8:])) if avoid else ""
    for attempt in range(3):
        out = llm.ask(f"You are an interviewer. Ask exactly ONE {difficulty} {mode} interview question about the "
                      f"given topic. Output only the question.{hint} {llm.lang_rule(lang)}",
                      f"{topic} (variation {attempt + 1}, seed {random.randint(1, 9999)})", temperature=0.9)
        if out and _norm(out) not in banned:
            return out.strip()
    return None


def pick_question(topic: str, source: str, s: InterviewSession, difficulty: str) -> dict | None:
    asked_ids = {q["id"] for q in s.asked}
    asked_text = [q["question"] for q in s.asked]
    subject = topic if topic in SUBJECTS else None
    cands = [q for q in rag.query_questions(topic, MODE_TYPE[s.mode], subject, n=10)
             if q["id"] not in asked_ids and _norm(q["question"]) not in {_norm(t) for t in asked_text}]
    if cands:
        q = next((c for c in cands if c["difficulty"] == difficulty), cands[0])
        return {"id": q["id"], "topic": q["topic"], "question": q["question"], "keywords": q["keywords"],
                "difficulty": q["difficulty"], "source": source}
    text = _generate(topic, s.mode, difficulty, s.language, asked_text)
    if text is None:
        return None
    return {"id": f"gen-{len(s.asked) + 1}", "topic": topic, "question": text, "keywords": [],
            "difficulty": difficulty, "source": source if source != "bank" else "llm"}


def next_question(db: Session, s: InterviewSession, last_score: float | None = None, last_topic: str | None = None):
    """Weak answer -> easier question on SAME topic; strong -> harder; else next planned topic.
    Never repeats a question. Returns None when no NEW question is available."""
    if s.mode == "resume":  # fixed list built from the resume, no follow-ups, never repeats
        asked_ids = {x["id"] for x in s.asked}
        while s.plan_idx < len(s.plan):
            e = s.plan[s.plan_idx]
            s.plan_idx += 1
            if e["q"]["id"] not in asked_ids:
                return _record(db, s, dict(e["q"]))
        db.commit()
        return None
    prev_followup = bool(s.asked) and s.asked[-1].get("source") == "followup"
    if last_score is not None and last_topic and (last_score < 5 or last_score >= 8) and not prev_followup:
        q = pick_question(last_topic, "followup", s, "easy" if last_score < 5 else "hard")
        if q:
            return _record(db, s, q)
    if s.plan:
        diff = "easy" if not s.asked else "medium"
        for _ in range(len(s.plan)):  # try each planned topic once until one gives a NEW question
            entry = s.plan[s.plan_idx % len(s.plan)]
            s.plan_idx += 1
            q = pick_question(entry["topic"], entry["source"], s, diff)
            if q:
                return _record(db, s, q)
    db.commit()
    return None


def _record(db, s, q):
    s.asked = s.asked + [q]  # reassign so SQLAlchemy sees the JSON change
    db.commit()
    return q


def _clamp(x) -> float:
    try:
        return max(0.0, min(10.0, float(x)))
    except Exception:
        return 0.0


def evaluate(question: str, answer: str, keywords: list[str], mode: str, lang: str = "en") -> dict:
    """Rubric: correctness, completeness, clarity (0-10 each)."""
    if len(answer.split()) < 3:
        return {"correctness": 0, "completeness": 0, "clarity": 0, "avg": 0, "missing": keywords[:5],
                "feedback": "No real answer given. Try at least 2-3 sentences.", "method": "rule"}
    low = answer.lower()
    hit = [k for k in keywords if k.lower() in low]
    cov = len(hit) / len(keywords) * 10 if keywords else None
    n = len(answer.split())
    clarity_rule = 8 if 20 <= n <= 180 else 5 if n >= 8 else 3
    missing = [k for k in keywords if k.lower() not in low][:5]
    data = llm.ask_json(
        "You are a strict but kind interviewer. Score the candidate's answer. Return JSON: "
        '{"correctness":0-10,"completeness":0-10,"clarity":0-10,"feedback":"2 short sentences"}. '
        f"{llm.lang_rule(lang)} (feedback only; keep JSON keys in English)",
        f"Question: {question}\nAnswer: {answer}")
    if data and all(k in data for k in ("correctness", "completeness", "clarity")):
        corr, comp, clar = _clamp(data["correctness"]), _clamp(data["completeness"]), _clamp(data["clarity"])
        if cov is not None:  # blend with keyword coverage so a lenient LLM can't inflate scores
            comp, corr = (comp + cov) / 2, (corr + cov) / 2
        fb, method = str(data.get("feedback", "")), "llm+keywords" if cov is not None else "llm"
    else:
        corr = comp = cov if cov is not None else 5.0
        clar, method = clarity_rule, "rule"
        fb = ("Good coverage." if (cov or 0) >= 7 else "Your answer is missing some key points.")
        fb += f" Try to mention: {', '.join(missing)}." if missing else ""
    return {"correctness": round(corr, 1), "completeness": round(comp, 1), "clarity": round(clar, 1),
            "avg": round((corr + comp + clar) / 3, 1), "missing": missing, "feedback": fb, "method": method}
