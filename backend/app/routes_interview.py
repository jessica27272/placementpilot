"""Interview sessions (with memory), dashboard, roadmap, GitHub/LinkedIn analyzers, voice fallback."""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import interview, llm, memory, profile, rag, roadmap
from .db import get_db
from .models import (Application, InterviewAnswer, InterviewSession, Resume, StudentWeakTopic)
from .routes_jobs import STATUSES
from .routes_resume import student_or_404

router = APIRouter()


class StartIn(BaseModel):
    student_id: int
    mode: str = "technical"
    company: str = ""
    jd: str = ""
    language: str = "en"
    resume_id: int | None = None


class AnswerIn(BaseModel):
    question_id: str
    answer: str


@router.get("/interview/companies")
def companies():
    return {"companies": list(rag.companies().keys()), "modes": list(interview.MODE_TYPE.keys())}


@router.post("/interview/start")
def start(b: StartIn, db: Session = Depends(get_db)):
    student_or_404(db, b.student_id)
    parsed = None
    if b.mode == "resume":
        r = db.get(Resume, b.resume_id) if b.resume_id else None
        if not r:
            raise HTTPException(400, "Upload a resume first (Resume tab) to get questions from it.")
        parsed = r.parsed
    if b.mode not in interview.MODE_TYPE:
        raise HTTPException(400, f"mode must be one of {list(interview.MODE_TYPE)}")
    s = InterviewSession(student_id=b.student_id, mode=b.mode, company=b.company, jd=b.jd, language=b.language)
    db.add(s)
    db.commit()
    weak = memory.top_weak_topics(db, b.student_id, 3) if b.mode in ("technical", "coding") else []
    s.plan = interview.build_plan(db, s, parsed)  # MEMORY is read here, at session start
    db.commit()
    q = interview.next_question(db, s)
    return {"session_id": s.id, "question": q,
            "memory_used": [{"topic": w.topic, "confidence": w.confidence_score, "times_tested": w.times_tested} for w in weak],
            "warning": llm.last_error()}


@router.post("/interview/{sid}/answer")
def answer(sid: int, b: AnswerIn, db: Session = Depends(get_db)):
    s = db.get(InterviewSession, sid)
    if not s:
        raise HTTPException(404, "Session not found.")
    q = next((x for x in s.asked if x["id"] == b.question_id), None)
    if not q:
        raise HTTPException(400, "Unknown question for this session.")
    ev = interview.evaluate(q["question"], b.answer, q.get("keywords", []), s.mode, s.language)
    db.add(InterviewAnswer(session_id=sid, topic=q["topic"], question=q["question"], answer=b.answer,
                           correctness=ev["correctness"], completeness=ev["completeness"], clarity=ev["clarity"],
                           feedback=ev["feedback"]))
    db.commit()
    row = memory.update_weak_topic(db, s.student_id, q["topic"], ev["avg"]) if s.mode != "resume" else None  # MEMORY WRITE after every answer
    scores = [(a.correctness + a.completeness + a.clarity) / 3 for a in db.query(InterviewAnswer).filter_by(session_id=sid)]
    s.avg_score = round(sum(scores) / len(scores), 2)
    db.commit()
    nxt = interview.next_question(db, s, ev["avg"], q["topic"])
    return {"evaluation": ev, "memory": ({"topic": row.topic, "confidence": row.confidence_score, "times_tested": row.times_tested,
                                           "is_weak": row.confidence_score < memory.WEAK_THRESHOLD} if row else None),
            "next_question": nxt, "session_avg": s.avg_score, "warning": llm.last_error()}


@router.post("/interview/{sid}/finish")
def finish(sid: int, db: Session = Depends(get_db)):
    s = db.get(InterviewSession, sid)
    if not s:
        raise HTTPException(404, "Session not found.")
    s.finished = True
    db.commit()
    return {"avg_score": s.avg_score, "questions": len(s.asked)}


@router.get("/dashboard/{student_id}")
def dashboard(student_id: int, db: Session = Depends(get_db)):
    weak = db.query(StudentWeakTopic).filter_by(student_id=student_id).order_by(StudentWeakTopic.confidence_score).all()
    sessions = db.query(InterviewSession).filter(InterviewSession.student_id == student_id,
                                                 InterviewSession.avg_score.isnot(None)).order_by(InterviewSession.id).all()
    resumes = db.query(Resume).filter_by(student_id=student_id).order_by(Resume.id).all()
    apps = db.query(Application).filter_by(student_id=student_id).all()
    return {"weak_topics": [{"topic": w.topic, "confidence": round(w.confidence_score * 100), "times_tested": w.times_tested} for w in weak],
            "session_scores": [{"session": i + 1, "mode": s.mode, "score": s.avg_score} for i, s in enumerate(sessions)],
            "ats_history": [{"version": f"v{r.version} (#{r.id})", "score": r.ats_score} for r in resumes],
            "funnel": [{"status": st, "count": sum(1 for a in apps if a.status == st)} for st in STATUSES]}


class RoadmapIn(BaseModel):
    student_id: int
    missing_skills: list[str]


@router.post("/roadmap")
def make_roadmap(b: RoadmapIn, db: Session = Depends(get_db)):
    return {"steps": roadmap.build_roadmap(db, b.student_id, b.missing_skills),
            "note": "Courses marked 'verify' are well-known names/URLs - please confirm they still exist before relying on them."}


class GitHubIn(BaseModel):
    username: str
    resume_id: int | None = None


class LinkedInIn(BaseModel):
    text: str
    resume_id: int | None = None
    language: str = "en"


@router.post("/profile/github")
def github(b: GitHubIn, db: Session = Depends(get_db)):
    r = db.get(Resume, b.resume_id) if b.resume_id else None
    return profile.analyze_github(b.username.strip(), r.raw_text if r else "")


@router.post("/profile/linkedin")
async def linkedin(b: LinkedInIn, db: Session = Depends(get_db)):
    r = db.get(Resume, b.resume_id) if b.resume_id else None
    return profile.analyze_linkedin(b.text, r.raw_text if r else "", b.language)


@router.post("/voice/transcribe")
async def transcribe(file: UploadFile = File(...)):
    """OPTIONAL local Whisper fallback (pip install faster-whisper). Browser Web Speech API is the default."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise HTTPException(501, "Local Whisper not installed. Use browser voice (Chrome/Edge) or: pip install faster-whisper")
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".webm") as f:
        f.write(await file.read())
        f.flush()
        segments, _ = WhisperModel("tiny", compute_type="int8").transcribe(f.name)
        return {"text": " ".join(s.text for s in segments).strip()}
