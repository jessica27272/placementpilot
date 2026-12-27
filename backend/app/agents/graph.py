"""LangGraph pipeline: Orchestrator -> Ingestion -> Analysis -> goal check -> (Rewrite -> HUMAN APPROVAL)
-> Recommendation. Every node appends to state['log'] so the UI can show which agent is working."""
import operator
import time
import uuid
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .. import ats, jobs as jobs_mod, matching, rewrite
from ..db import SessionLocal
from ..models import JobMatch, Resume
from ..parsing import parse_resume, resume_to_text
from ..skills import GOAL_QUERIES, GOAL_SKILLS, find_skills


class PilotState(TypedDict, total=False):
    """Shared typed state passed between all agents."""
    student_id: int
    resume_id: int
    goal: str
    custom_query: str
    language: str
    always_propose: bool
    text: str
    parsed: dict
    ats_score: int
    mismatch: bool
    goal_coverage: float
    missing_goal_skills: list
    proposed_changes: list
    decision: dict
    as_is: bool
    jobs: list
    warnings: Annotated[list, operator.add]
    log: Annotated[list, operator.add]  # accumulates across nodes


def L(agent: str, msg: str) -> list:
    return [{"agent": agent, "msg": msg, "ts": time.strftime("%H:%M:%S")}]


# ---------------- nodes ----------------
def orchestrator(s):
    plan = "ingest -> analyze -> check goal fit -> " + ("propose fixes -> approval -> " if s.get("always_propose") else "(fix only if mismatch) -> ") + "recommend jobs"
    return {"log": L("Orchestrator", f"Plan: {plan}")}


def ingestion(s):
    db = SessionLocal()
    try:
        r = db.get(Resume, s["resume_id"])
        parsed = r.parsed or parse_resume(r.raw_text)
        return {"text": r.raw_text, "parsed": parsed, "log": L("Document Ingestion", f"Loaded resume v{r.version} ({len(r.raw_text.split())} words)")}
    finally:
        db.close()


def analysis(s):
    res = ats.score_resume(s["parsed"], s["text"])
    return {"ats_score": res["score"], "log": L("Resume Analysis", f"ATS score {res['score']}/100, {len(res['issues'])} issues")}


def check_goal(s):
    need = GOAL_SKILLS.get(s.get("goal", "custom"), [])
    have = find_skills(s["text"])
    cov = len([x for x in need if x in have]) / len(need) if need else 1.0
    missing = [x for x in need if x not in have]
    mism = cov < 0.5
    return {"goal_coverage": round(cov, 2), "missing_goal_skills": missing, "mismatch": mism,
            "log": L("Job Recommendation", f"Goal '{s.get('goal')}' skill coverage {round(cov * 100)}% -> {'MISMATCH' if mism else 'ok'}")}


def route_after_check(s):
    return "propose_fix" if (s.get("mismatch") or s.get("always_propose")) else "recommend"


def propose_fix(s):
    from .. import llm
    ch = rewrite.propose_changes(s["parsed"], s.get("language", "en"))
    warn = [w] if (w := llm.last_error()) else []
    return {"proposed_changes": ch, "warnings": warn, "log": L("Resume Rewrite", f"Proposed {len(ch)} change(s) - waiting for your approval")}


def await_approval(s):
    """Human-in-the-loop: graph PAUSES here until the user decides (LangGraph interrupt)."""
    decision = interrupt({"changes": s.get("proposed_changes", [])})
    return {"decision": decision, "log": L("Orchestrator", f"User approved {len(decision.get('approved_ids', []))} change(s)")}


def route_after_approval(s):
    return "apply_fix" if s.get("decision", {}).get("approved_ids") else "recommend_as_is"


def apply_fix(s):
    d = s["decision"]
    new = rewrite.apply_changes(s["parsed"], s["proposed_changes"], d["approved_ids"], d.get("edits"))
    text = resume_to_text(new)
    score = ats.score_resume(new, text)
    db = SessionLocal()
    try:
        old = db.get(Resume, s["resume_id"])
        row = Resume(student_id=old.student_id, version=old.version + 1, original_text=old.original_text, raw_text=text,
                     parsed=new, ats_score=score["score"], ats_breakdown=score, template=old.template)
        db.add(row)
        db.commit()
        rid = row.id
    finally:
        db.close()
    return {"resume_id": rid, "parsed": new, "text": text, "ats_score": score["score"],
            "log": L("Resume Rewrite", f"Saved approved changes as new version; ATS now {score['score']}")}


def make_recommend(as_is: bool):
    def recommend(s):
        q = s.get("custom_query") or GOAL_QUERIES.get(s.get("goal", ""), "") or "software"
        found, warns = jobs_mod.fetch_jobs(q)
        ranked = matching.rank_jobs(s["text"], found)[:15]
        db = SessionLocal()
        try:
            for j in ranked[:10]:
                db.add(JobMatch(student_id=s["student_id"], resume_id=s["resume_id"], job_ext_id=j["id"], title=j["title"],
                                company=j["company"], location=j["location"], url=j["url"], source=j["source"],
                                match_pct=j["match_pct"], matching_skills=j["matching_skills"], missing_skills=j["missing_skills"]))
            db.commit()
        finally:
            db.close()
        note = "recommended jobs matching your resume AS IS" if as_is else "ranked live jobs"
        return {"jobs": ranked, "as_is": as_is, "warnings": warns,
                "log": L("Job Matching", f"{len(ranked)} {note} for '{q}'")}
    return recommend


# ---------------- graph wiring ----------------
def build_graph():
    g = StateGraph(PilotState)
    for name, fn in [("orchestrator", orchestrator), ("ingestion", ingestion), ("analysis", analysis),
                     ("check_goal", check_goal), ("propose_fix", propose_fix), ("await_approval", await_approval),
                     ("apply_fix", apply_fix), ("recommend", make_recommend(False)), ("recommend_as_is", make_recommend(True))]:
        g.add_node(name, fn)
    g.add_edge(START, "orchestrator")
    g.add_edge("orchestrator", "ingestion")
    g.add_edge("ingestion", "analysis")
    g.add_edge("analysis", "check_goal")
    g.add_conditional_edges("check_goal", route_after_check, {"propose_fix": "propose_fix", "recommend": "recommend"})
    g.add_edge("propose_fix", "await_approval")
    g.add_conditional_edges("await_approval", route_after_approval, {"apply_fix": "apply_fix", "recommend_as_is": "recommend_as_is"})
    g.add_edge("apply_fix", "recommend")
    g.add_edge("recommend", END)
    g.add_edge("recommend_as_is", END)
    return g.compile(checkpointer=MemorySaver())  # pending approvals live in memory (lost on restart)


_graph = None


def graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


def summary(thread_id: str) -> dict:
    cfg = {"configurable": {"thread_id": thread_id}}
    snap = graph().get_state(cfg)
    v = snap.values
    waiting = bool(snap.next)
    return {"thread_id": thread_id, "status": "awaiting_approval" if waiting else "done",
            "changes": v.get("proposed_changes", []) if waiting else [], "mismatch": v.get("mismatch", False),
            "goal_coverage": v.get("goal_coverage"), "missing_goal_skills": v.get("missing_goal_skills", []),
            "resume_id": v.get("resume_id"), "ats_score": v.get("ats_score"), "jobs": v.get("jobs", []),
            "as_is": v.get("as_is", False), "warnings": v.get("warnings", []), "log": v.get("log", [])}


def start(**init) -> dict:
    tid = uuid.uuid4().hex
    graph().invoke(init, {"configurable": {"thread_id": tid}})
    return summary(tid)


def decide(thread_id: str, decision: dict) -> dict:
    graph().invoke(Command(resume=decision), {"configurable": {"thread_id": thread_id}})
    return summary(thread_id)
