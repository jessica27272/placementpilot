"""Semantic resume<->job matching with local sentence-transformers (all-MiniLM-L6-v2).
If embeddings are not available we fall back to skill overlap only (and say so)."""
import numpy as np

from .skills import find_skills

_model = None
_model_failed = False


def embed(texts: list[str]):
    """Returns normalized embeddings (n x d) or None if the model cannot be loaded."""
    global _model, _model_failed
    if _model_failed:
        return None
    try:
        if _model is None:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
        return np.asarray(_model.encode(texts, normalize_embeddings=True))
    except Exception:
        _model_failed = True
        return None


def combine(sem: float | None, skill: float | None) -> tuple[float, str]:
    """MiniLM cosine for resume-vs-JD is usually 0.15-0.6, so rescale before mixing."""
    scaled = None if sem is None else min(1.0, max(0.0, (sem - 0.1) / 0.5))
    if scaled is not None and skill is not None:
        return 0.6 * scaled + 0.4 * skill, "semantic+skills"
    if scaled is not None:
        return scaled, "semantic"
    if skill is not None:
        return skill, "skills-only"
    return 0.0, "none"


def match_one(resume_text: str, job_text: str, resume_vec=None, job_vec=None) -> dict:
    rs, js = find_skills(resume_text), find_skills(job_text)
    skill = len(rs & js) / len(js) if js else None
    sem = float(np.dot(resume_vec, job_vec)) if resume_vec is not None and job_vec is not None else None
    score, method = combine(sem, skill)
    return {"match_pct": round(score * 100), "matching_skills": sorted(rs & js),
            "missing_skills": sorted(js - rs), "method": method}


def rank_jobs(resume_text: str, jobs: list[dict]) -> list[dict]:
    if not jobs:
        return []
    texts = [f"{j['title']}. {j['description'][:1500]}" for j in jobs]
    vecs = embed([resume_text[:3000]] + texts)
    out = []
    for i, j in enumerate(jobs):
        m = match_one(resume_text, texts[i], vecs[0] if vecs is not None else None,
                      vecs[i + 1] if vecs is not None else None)
        out.append({**j, **m})
    return sorted(out, key=lambda x: x["match_pct"], reverse=True)
