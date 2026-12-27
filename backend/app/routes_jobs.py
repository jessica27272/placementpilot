"""Job search, application tracker (Kanban), alerts and notifications."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import alerts, jobs, matching
from .db import get_db
from .models import Application, JobAlert, Notification, Resume

router = APIRouter()
STATUSES = ["saved", "applied", "interview", "offer", "rejected"]


@router.get("/jobs/search")
def search(q: str, location: str = "", resume_id: int | None = None, db: Session = Depends(get_db)):
    found, warns = jobs.fetch_jobs(q, location)
    r = db.get(Resume, resume_id) if resume_id else None
    ranked = matching.rank_jobs(r.raw_text, found)[:30] if r else found[:30]
    if not found:
        warns.append("No live results. Use the search links below.")
    return {"jobs": ranked, "links": jobs.search_links(q, location), "warnings": warns}


class AppIn(BaseModel):
    student_id: int
    title: str
    company: str = ""
    url: str = ""
    status: str = "saved"
    notes: str = ""


class AppPatch(BaseModel):
    status: str | None = None
    notes: str | None = None


def _app(a: Application):
    return {"id": a.id, "title": a.title, "company": a.company, "url": a.url, "status": a.status, "notes": a.notes,
            "applied_date": a.applied_date, "updated_at": a.updated_at}


@router.get("/applications")
def list_apps(student_id: int, db: Session = Depends(get_db)):
    return [_app(a) for a in db.query(Application).filter_by(student_id=student_id).order_by(Application.id.desc())]


@router.post("/applications")
def add_app(b: AppIn, db: Session = Depends(get_db)):
    if b.status not in STATUSES:
        raise HTTPException(400, f"Status must be one of {STATUSES}")
    old = db.query(Application).filter_by(student_id=b.student_id, url=b.url).first() if b.url else None
    if old:  # same job again -> just move it to the new status (no duplicates)
        old.status = b.status
        if b.status == "applied" and not old.applied_date:
            old.applied_date = datetime.now(timezone.utc)
        db.commit()
        return _app(old)
    a = Application(**b.model_dump(), applied_date=datetime.now(timezone.utc) if b.status == "applied" else None)
    db.add(a)
    db.commit()
    return _app(a)


@router.patch("/applications/{aid}")
def patch_app(aid: int, b: AppPatch, db: Session = Depends(get_db)):
    a = db.get(Application, aid)
    if not a:
        raise HTTPException(404, "Application not found.")
    if b.status:
        if b.status not in STATUSES:
            raise HTTPException(400, f"Status must be one of {STATUSES}")
        if b.status == "applied" and not a.applied_date:
            a.applied_date = datetime.now(timezone.utc)
        a.status = b.status
    if b.notes is not None:
        a.notes = b.notes
    db.commit()
    return _app(a)


@router.delete("/applications/{aid}")
def del_app(aid: int, db: Session = Depends(get_db)):
    a = db.get(Application, aid)
    if a:
        db.delete(a)
        db.commit()
    return {"ok": True}


class AlertIn(BaseModel):
    student_id: int
    query: str
    location: str = ""


@router.get("/alerts")
def list_alerts(student_id: int, db: Session = Depends(get_db)):
    return [{"id": a.id, "query": a.query, "location": a.location, "active": a.active}
            for a in db.query(JobAlert).filter_by(student_id=student_id)]


@router.post("/alerts")
def add_alert(b: AlertIn, db: Session = Depends(get_db)):
    a = JobAlert(**b.model_dump())
    db.add(a)
    db.commit()
    return {"id": a.id}


@router.delete("/alerts/{aid}")
def del_alert(aid: int, db: Session = Depends(get_db)):
    a = db.get(JobAlert, aid)
    if a:
        db.delete(a)
        db.commit()
    return {"ok": True}


@router.post("/alerts/run-now")
def run_now(student_id: int):
    return {"notifications_created": alerts.run_alerts(student_id)}


@router.get("/notifications")
def notifications(student_id: int, db: Session = Depends(get_db)):
    rows = db.query(Notification).filter_by(student_id=student_id).order_by(Notification.id.desc()).limit(30)
    return [{"id": n.id, "message": n.message, "is_read": n.is_read, "created_at": n.created_at} for n in rows]


@router.post("/notifications/{nid}/read")
def read_notification(nid: int, db: Session = Depends(get_db)):
    n = db.get(Notification, nid)
    if n:
        n.is_read = True
        db.commit()
    return {"ok": True}
