"""AGENT MEMORY: student_weak_topics. Updated after EVERY answer, read at the START of every session."""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from .models import StudentWeakTopic

WEAK_THRESHOLD = 0.6  # confidence below this = "weak"
ALPHA = 0.4  # weight of the newest answer (exponential moving average)


def norm(topic: str) -> str:
    return " ".join(topic.lower().split())[:120]


def update_weak_topic(db: Session, student_id: int, topic: str, score10: float) -> StudentWeakTopic:
    """First answer sets confidence directly (so one weak answer is noticed immediately);
    later answers blend: new = (1-ALPHA)*old + ALPHA*score."""
    topic, s = norm(topic), max(0.0, min(10.0, score10)) / 10
    row = db.query(StudentWeakTopic).filter_by(student_id=student_id, topic=topic).first()
    if row is None:
        row = StudentWeakTopic(student_id=student_id, topic=topic, confidence_score=round(s, 3), times_tested=1)
        db.add(row)
    else:
        row.confidence_score = round((1 - ALPHA) * row.confidence_score + ALPHA * s, 3)
        row.times_tested += 1
    row.last_tested_date = datetime.now(timezone.utc)
    db.commit()
    return row


def top_weak_topics(db: Session, student_id: int, limit: int = 3) -> list[StudentWeakTopic]:
    return (db.query(StudentWeakTopic)
            .filter(StudentWeakTopic.student_id == student_id, StudentWeakTopic.confidence_score < WEAK_THRESHOLD)
            .order_by(StudentWeakTopic.confidence_score.asc(), StudentWeakTopic.last_tested_date.asc())
            .limit(limit).all())
