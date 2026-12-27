"""Rule-based ATS scoring (deterministic, explainable, works without any LLM),
weak-bullet detection and the JD keyword optimizer."""
import re
from collections import Counter

from .skills import find_skills

ACTION_VERBS = set("""built developed designed implemented created led managed analyzed optimized automated
deployed engineered integrated improved reduced increased launched delivered architected trained tested
collaborated established configured migrated refactored researched presented organized coordinated
produced streamlined resolved mentored wrote simulated evaluated achieved maintained scaled secured
visualized extracted constructed fine-tuned fixed debugged contributed initiated spearheaded""".split())
WEAK_START = re.compile(r"^(responsible for|worked on|helped|involved in|duties|tasked with|assisted|"
                        r"participated in|hands-on|good knowledge)", re.I)


def _has_links(p):
    l = p.get("links", {})
    return bool(l.get("github") or l.get("linkedin"))


def collect_bullets(p: dict) -> list[dict]:
    out = []
    for sec in ("projects", "experience"):
        for ii, it in enumerate(p.get(sec, [])):
            for bi, b in enumerate(it.get("bullets", [])):
                out.append({"section": sec, "item": ii, "bullet": bi, "text": b})
    return out


def weak_bullets(p: dict) -> list[dict]:
    res = []
    for b in collect_bullets(p):
        probs, t = [], b["text"].strip()
        first = re.sub(r"[^a-z\-]", "", t.split()[0].lower()) if t.split() else ""
        if WEAK_START.match(t) or first not in ACTION_VERBS:
            probs.append("does not start with a strong action verb")
        if not re.search(r"\d", t):
            probs.append("no measurable impact (number, %, users, time saved)")
        if len(t.split()) < 6:
            probs.append("too short / vague")
        if probs:
            res.append({**b, "problems": probs})
    return res


def score_resume(p: dict, text: str) -> dict:
    """0-100 score with breakdown + a list of human-readable issues."""
    issues, bd = [], {}
    found = set(p.get("sections_found", []))

    def add(name, got, mx):
        bd[name] = {"score": round(got, 1), "max": mx}

    s = 0
    for key, pts in (("education", 7), ("skills", 7)):
        if key in found:
            s += pts
        else:
            issues.append({"severity": "high", "section": key, "message": f"Missing '{key.title()}' section."})
    if found & {"projects", "experience"}:
        s += 8
    else:
        issues.append({"severity": "high", "section": "projects",
                       "message": "No Projects or Experience section - recruiters need proof of work."})
    if "summary" in found:
        s += 3
    else:
        issues.append({"severity": "low", "section": "summary", "message": "No short Summary at the top."})
    add("Sections", s, 25)

    c = 0
    c += 4 if p.get("email") else 0
    c += 3 if p.get("phone") else 0
    c += 3 if _has_links(p) else 0
    if not p.get("email"):
        issues.append({"severity": "high", "section": "contact", "message": "No email address found."})
    if not p.get("phone"):
        issues.append({"severity": "medium", "section": "contact", "message": "No phone number found."})
    if not _has_links(p):
        issues.append({"severity": "low", "section": "contact", "message": "Add GitHub/LinkedIn links."})
    add("Contact info", c, 10)

    bullets = collect_bullets(p)
    verb_ok = sum(1 for b in bullets if re.sub(r"[^a-z\-]", "", (b["text"].split() or [""])[0].lower()) in ACTION_VERBS)
    num_ok = sum(1 for b in bullets if re.search(r"\d", b["text"]))
    n = len(bullets)
    add("Bullet quality", (min(n, 6) / 6) * 8 + (verb_ok / n * 12 if n else 0), 20)
    add("Measurable impact", (num_ok / n * 15) if n else 0, 15)
    if n == 0:
        issues.append({"severity": "high", "section": "bullets",
                       "message": "No bullet points found. Use short bullets under each project/job."})
    elif num_ok / n < 0.4:
        issues.append({"severity": "medium", "section": "bullets",
                       "message": f"Only {num_ok} of {n} bullets contain numbers. Add real, truthful metrics."})
    if n and verb_ok / n < 0.6:
        issues.append({"severity": "medium", "section": "bullets",
                       "message": "Many bullets do not start with a strong action verb (Built, Developed...)."})

    ns = len(find_skills(text))
    add("Skills coverage", min(ns, 10) / 10 * 15, 15)
    if ns < 5:
        issues.append({"severity": "medium", "section": "skills",
                       "message": "Few recognisable technical skills. List tools/languages you really know."})

    words = len(text.split())
    ln = 10 if 150 <= words <= 750 else 5 if 80 <= words < 150 or 750 < words <= 1100 else 2
    if words > 750:
        issues.append({"severity": "medium", "section": "format", "message": f"{words} words - aim for 1-2 pages."})
    if words < 150:
        issues.append({"severity": "medium", "section": "format", "message": "Resume looks very short."})
    add("Length", ln, 10)
    add("Formatting", 5 if (n and len(found) >= 3) else 2, 5)
    total = round(sum(v["score"] for v in bd.values()))
    return {"score": min(100, total), "breakdown": bd, "issues": issues}


def analyze(p: dict, text: str) -> dict:
    ats = score_resume(p, text)
    return {"ats": ats, "weak_bullets": weak_bullets(p),
            "missing_sections": [k for k in ("summary", "education", "skills", "projects", "experience")
                                 if k not in p.get("sections_found", [])]}


# ---------- JD keyword optimizer ----------
_nlp = None


def _noun_phrases(text: str) -> list[str]:
    global _nlp
    try:
        if _nlp is None:
            import spacy
            _nlp = spacy.load("en_core_web_sm")
        return [c.text.lower().strip() for c in _nlp(text[:6000]).noun_chunks]
    except Exception:  # spaCy/model missing -> plain word frequency
        return re.findall(r"[a-zA-Z][a-zA-Z+#.]{3,}", text.lower())


STOP = set("experience ability knowledge team work skills years strong good candidate role company "
           "responsibilities requirements working etc using".split())


def keyword_optimizer(resume_text: str, jd: str) -> dict:
    rs, js = find_skills(resume_text), find_skills(jd)
    missing_skills = sorted(js - rs)
    freq = Counter(w for w in _noun_phrases(jd) if 3 < len(w) < 30 and w not in STOP)
    rl = resume_text.lower()
    extras = [w for w, c in freq.most_common(40) if c >= 2 and w not in rl and w not in missing_skills][:10]
    where = lambda s: ("Skills section (only if you have really used it) and, if true, one Project bullet that "
                       f"shows how you used {s}.")
    return {"matched_skills": sorted(rs & js), "missing_skills": missing_skills,
            "other_keywords": extras,
            "suggestions": [{"keyword": s, "where": where(s)} for s in missing_skills],
            "note": "Add a keyword ONLY if it is true for you. If you are learning it, say 'learning' or build a small project first."}
