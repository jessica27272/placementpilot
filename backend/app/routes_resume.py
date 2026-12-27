"""Students, resume upload/analysis/export, and the LangGraph pipeline endpoints."""
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import ats, export, llm, rewrite
from .config import settings
from .agents import graph as pipeline
from .db import get_db
from .models import Resume, Student
from .parsing import condense, extract_links, extract_text, merge_links, parse_resume, resume_to_text

router = APIRouter()


class StudentIn(BaseModel):
    name: str
    email: str | None = None
    language: str = "en"


class StudentPatch(BaseModel):
    name: str | None = None
    email: str | None = None
    language: str | None = None
    telegram_chat_id: str | None = None


def student_or_404(db, sid) -> Student:
    s = db.get(Student, sid)
    if not s:
        raise HTTPException(404, "Student not found. Create a profile first.")
    return s


@router.post("/students")
def create_student(b: StudentIn, db: Session = Depends(get_db)):
    s = Student(name=b.name.strip() or "Student", email=b.email, language=b.language)
    db.add(s)
    db.commit()
    return {"id": s.id, "name": s.name, "language": s.language}


@router.get("/students/{sid}")
def get_student(sid: int, db: Session = Depends(get_db)):
    s = student_or_404(db, sid)
    return {"id": s.id, "name": s.name, "email": s.email, "language": s.language, "telegram_chat_id": s.telegram_chat_id}


@router.patch("/students/{sid}")
def patch_student(sid: int, b: StudentPatch, db: Session = Depends(get_db)):
    s = student_or_404(db, sid)
    for k, v in b.model_dump(exclude_none=True).items():
        setattr(s, k, v)
    db.commit()
    return {"ok": True}


def _dir(sid: int) -> Path:
    return Path(settings.upload_dir) / f"student_{sid}"


def _save_original(sid: int, filename: str, data: bytes, parsed: dict):
    """Keep the uploaded file so a .docx can be edited in place later (same look)."""
    try:
        d = _dir(sid)
        d.mkdir(parents=True, exist_ok=True)
        for f in d.glob("orig.*"):
            f.unlink()
        (d / f"orig{Path(filename).suffix.lower()}").write_bytes(data)
        (d / "orig.json").write_text(json.dumps(parsed))
    except OSError:
        pass


def _original(sid: int):
    d = _dir(sid)
    try:
        if (d / "orig.docx").exists() and (d / "orig.json").exists():
            return (d / "orig.docx").read_bytes(), json.loads((d / "orig.json").read_text())
    except (OSError, ValueError):
        pass
    return None


def payload(r: Resume, warnings=None) -> dict:
    a = ats.analyze(r.parsed, r.raw_text)
    return {"resume_id": r.id, "version": r.version, "template": r.template, "parsed": r.parsed,
            "ats": a["ats"], "weak_bullets": a["weak_bullets"], "missing_sections": a["missing_sections"],
            "has_original_docx": _original(r.student_id) is not None, "warnings": warnings or []}


def save_version(db: Session, old: Resume, new_parsed: dict) -> Resume:
    text = resume_to_text(new_parsed)
    score = ats.score_resume(new_parsed, text)
    row = Resume(student_id=old.student_id, version=old.version + 1, original_text=old.original_text, raw_text=text,
                 parsed=new_parsed, ats_score=score["score"], ats_breakdown=score, template=old.template)
    db.add(row)
    db.commit()
    return row


def get_or_404(db, rid) -> Resume:
    r = db.get(Resume, rid)
    if not r:
        raise HTTPException(404, "Resume not found.")
    return r


@router.post("/resumes/upload")
async def upload(student_id: int = Form(...), language: str = Form("en"), file: UploadFile = File(...),
                 db: Session = Depends(get_db)):
    student_or_404(db, student_id)
    data = await file.read()
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(413, "File too large (max 15 MB).")
    try:
        text, warns = extract_text(file.filename, data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if len(text.strip()) < 30:
        raise HTTPException(422, "No readable text found. If this is a scan, make sure Tesseract OCR is installed.")
    original = text
    text, condensed = condense(text, language)
    if condensed:
        warns.append("Long document: a condensed working copy was created. Your original text is kept untouched.")
        if (w := llm.last_error()):
            warns.append(w)
    parsed = merge_links(parse_resume(text), extract_links(file.filename, data))
    score = ats.score_resume(parsed, text)
    r = Resume(student_id=student_id, original_text=original, raw_text=text, parsed=parsed,
               ats_score=score["score"], ats_breakdown=score)
    db.add(r)
    db.commit()
    _save_original(student_id, file.filename, data, parsed)
    return payload(r, warns)


@router.get("/resumes")
def list_resumes(student_id: int, db: Session = Depends(get_db)):
    rows = db.query(Resume).filter_by(student_id=student_id).order_by(Resume.id.desc()).all()
    return [{"id": r.id, "version": r.version, "ats_score": r.ats_score, "created_at": r.created_at} for r in rows]


@router.get("/resumes/{rid}")
def get_resume(rid: int, db: Session = Depends(get_db)):
    return payload(get_or_404(db, rid))


class JDIn(BaseModel):
    jd: str


@router.post("/resumes/{rid}/keywords")
def keywords(rid: int, b: JDIn, db: Session = Depends(get_db)):
    return ats.keyword_optimizer(get_or_404(db, rid).raw_text, b.jd)


class LangIn(BaseModel):
    language: str = "en"


class InstructIn(BaseModel):
    instruction: str
    language: str = "en"


class ApplyIn(BaseModel):
    changes: list[dict]
    approved_ids: list[str] = []
    edits: dict[str, str] = {}


@router.post("/resumes/{rid}/suggest")
def suggest(rid: int, b: LangIn, db: Session = Depends(get_db)):
    """AI proposes fixes for weak bullets (fast: one model call)."""
    r = get_or_404(db, rid)
    changes = rewrite.propose_changes(r.parsed, b.language)
    return {"changes": changes, "warning": llm.last_error()}


@router.post("/resumes/{rid}/instruct")
def instruct(rid: int, b: InstructIn, db: Session = Depends(get_db)):
    """The user tells the AI what to change/add. Returns a proposal; nothing is saved until /apply."""
    if not b.instruction.strip():
        raise HTTPException(400, "Write what you want to change or add.")
    changes, note, warn = rewrite.propose_from_instruction(get_or_404(db, rid).parsed, b.instruction, b.language)
    return {"changes": changes, "note": note, "warning": warn}


@router.post("/resumes/{rid}/apply")
def apply(rid: int, b: ApplyIn, db: Session = Depends(get_db)):
    """Apply ONLY the approved changes -> saved as a NEW version (old versions stay)."""
    r = get_or_404(db, rid)
    if not b.approved_ids:
        raise HTTPException(400, "Tick at least one change to apply.")
    new = rewrite.apply_changes(r.parsed, b.changes, b.approved_ids, b.edits)
    return payload(save_version(db, r, new))


@router.get("/resumes/{rid}/preview", response_class=HTMLResponse)
def preview(rid: int, template: str = "fresher", pages: int = 2, db: Session = Depends(get_db)):
    return export.render_html(get_or_404(db, rid).parsed, template, pages, preview=True)


@router.get("/resumes/{rid}/pages")
def pages_info(rid: int, template: str = "fresher", pages: int = 2, style: str = "template", db: Session = Depends(get_db)):
    r = get_or_404(db, rid)
    notes = []
    if style == "original" and (o := _original(r.student_id)):
        notes = export.edit_original_docx(o[0], o[1], r.parsed)[1]
    return {"pages": export.page_count(r.parsed, template, pages), "target": pages, "notes": notes}


@router.get("/resumes/{rid}/export")
def export_resume(rid: int, template: str = "fresher", format: str = "docx", pages: int = 2, style: str = "template",
                  db: Session = Depends(get_db)):
    r = get_or_404(db, rid)
    try:
        if style == "original":
            o = _original(r.student_id)
            if format != "docx" or not o:
                raise HTTPException(400, "Original look works only when you uploaded a Word (.docx) resume, and only for DOCX download.")
            body, mime = export.edit_original_docx(o[0], o[1], r.parsed)[0], "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif format == "pdf":
            body, mime = export.to_pdf(r.parsed, template, pages), "application/pdf"
        else:
            body, mime = export.to_docx(r.parsed, template, pages), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Export failed ({type(e).__name__}). For PDF, WeasyPrint system libraries are needed (included in Docker).")
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="resume_{template}.{format}"'})


# ---------- LangGraph pipeline ----------
class PipelineIn(BaseModel):
    student_id: int
    resume_id: int
    goal: str = "software_dev"
    custom_query: str = ""
    language: str = "en"
    always_propose: bool = False


class DecisionIn(BaseModel):
    approved_ids: list[str] = []
    edits: dict[str, str] = {}


@router.post("/pipeline/start")
def pipeline_start(b: PipelineIn):
    try:
        return pipeline.start(**b.model_dump())
    except Exception as e:
        raise HTTPException(500, f"Pipeline failed: {type(e).__name__}: {e}")


@router.post("/pipeline/{tid}/decision")
def pipeline_decision(tid: str, b: DecisionIn):
    try:
        return pipeline.decide(tid, b.model_dump())
    except Exception as e:
        raise HTTPException(500, f"Could not continue pipeline (server may have restarted - start again): {e}")
