"""Skill-gap roadmap: missing skills -> ordered steps -> study notes (vector DB) + free courses."""
from sqlalchemy.orm import Session

from . import rag
from .models import CourseRecommendation
from .skills import ROADMAP_ORDER


def build_roadmap(db: Session, student_id: int, missing: list[str]) -> list[dict]:
    order = {s: i for i, s in enumerate(ROADMAP_ORDER)}
    ordered = sorted(set(missing), key=lambda s: order.get(s, 999))
    allc = rag.courses()
    steps = []
    for i, skill in enumerate(ordered, 1):
        cs = allc.get(skill, [])
        steps.append({"step": i, "skill": skill, "notes": rag.query_notes(skill), "courses": cs})
        for c in cs:
            db.add(CourseRecommendation(student_id=student_id, skill=skill, title=c["title"],
                                        provider=c["provider"], url=c.get("url"), verify=c.get("verify", True)))
    db.commit()
    return steps
