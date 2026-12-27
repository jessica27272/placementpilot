"""Job alerts: APScheduler checks saved searches; new jobs -> in-app notification (always)
+ Telegram and/or Gmail SMTP when configured. Missing config never breaks anything."""
import smtplib
from email.mime.text import MIMEText

import httpx
from apscheduler.schedulers.background import BackgroundScheduler

from .config import settings
from .db import SessionLocal
from .jobs import fetch_jobs
from .matching import rank_jobs
from .models import JobAlert, Notification, Resume, Student


def send_telegram(chat_id: str, text: str) -> bool:
    if not (settings.telegram_bot_token and chat_id):
        return False
    try:
        r = httpx.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
                       json={"chat_id": chat_id, "text": text}, timeout=10)
        return r.status_code == 200
    except Exception:
        return False


def send_email(to: str, subject: str, body: str) -> bool:
    if not (settings.smtp_user and settings.smtp_app_password and to):
        return False
    try:
        msg = MIMEText(body)
        msg["Subject"], msg["From"], msg["To"] = subject, settings.smtp_user, to
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as s:
            s.login(settings.smtp_user, settings.smtp_app_password)
            s.send_message(msg)
        return True
    except Exception:
        return False


def notify(db, student: Student, message: str):
    db.add(Notification(student_id=student.id, message=message))  # in-app fallback ALWAYS works
    db.commit()
    send_telegram(student.telegram_chat_id or "", message)
    send_email(student.email or "", "PlacementPilot job alert", message)


def run_alerts(student_id: int | None = None) -> int:
    """Check every active alert (optionally only one student's). Returns notifications created."""
    db, created = SessionLocal(), 0
    try:
        q = db.query(JobAlert).filter_by(active=True)
        if student_id:
            q = q.filter_by(student_id=student_id)
        for al in q.all():
            jobs, _ = fetch_jobs(al.query, al.location)
            seen = set(al.seen_ids or [])
            new = [j for j in jobs if j["id"] not in seen]
            if not new:
                continue
            res = db.query(Resume).filter_by(student_id=al.student_id).order_by(Resume.id.desc()).first()
            if res:
                new = [j for j in rank_jobs(res.raw_text, new) if j["match_pct"] >= 35] or new[:0]
            al.seen_ids = list(seen | {j["id"] for j in jobs})
            db.commit()
            if new:
                st = db.get(Student, al.student_id)
                blocks = [f"{j['title']}\n{j['company']} · {j.get('match_pct', '?')}% match\n{j['url']}" for j in new[:3]]
                notify(db, st, f"New jobs for '{al.query}'\n\n" + "\n\n".join(blocks))
                created += 1
    finally:
        db.close()
    return created


def start_scheduler():
    sch = BackgroundScheduler()
    sch.add_job(run_alerts, "interval", minutes=settings.alert_interval_minutes, id="job_alerts")
    sch.start()
    return sch
