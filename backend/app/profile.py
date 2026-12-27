"""GitHub (public REST API) and LinkedIn (user-pasted text only - no scraping) analyzers."""
import re
from collections import Counter

import httpx

from . import llm
from .config import settings
from .skills import find_skills


def analyze_github(username: str, resume_text: str = "") -> dict:
    m = re.search(r"github\.com/([A-Za-z0-9-]+)", username)
    username = (m.group(1) if m else username).strip().strip("/@ ")  # accepts link, @name or name
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "PlacementPilot"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    try:
        u = httpx.get(f"https://api.github.com/users/{username}", headers=headers, timeout=15)
        if u.status_code == 404:
            return {"error": f"No GitHub user named '{username}' was found. Check the spelling (we looked for exactly this name)."}
        if u.status_code == 403:
            return {"error": "GitHub rate limit hit (60 requests/hour without a token). Add GITHUB_TOKEN in .env or retry later."}
        u.raise_for_status()
        repos = httpx.get(f"https://api.github.com/users/{username}/repos", params={"per_page": 100, "sort": "updated"},
                          headers=headers, timeout=15).json()
    except Exception as e:
        return {"error": f"Could not reach GitHub ({type(e).__name__})."}
    own = [r for r in repos if not r.get("fork")]
    langs = Counter(r["language"] for r in own if r.get("language"))
    no_desc = [r["name"] for r in own if not r.get("description")]
    tips = []
    if len(own) < 4:
        tips.append("Add more original projects (aim for 4-6 good ones).")
    if no_desc:
        tips.append(f"Add a one-line description to: {', '.join(no_desc[:5])}.")
    if not u.json().get("bio"):
        tips.append("Add a short bio and pin your best 4-6 repositories.")
    gh_skills = {l.lower() for l in langs}
    resume_skills = find_skills(resume_text)
    return {"username": username,
            "profile": {"name": u.json().get("name"), "public_repos": u.json().get("public_repos"), "followers": u.json().get("followers")},
            "top_languages": langs.most_common(5), "stars": sum(r["stargazers_count"] for r in own),
            "repos": [{"name": r["name"], "desc": r.get("description"), "stars": r["stargazers_count"]} for r in own[:8]],
            "improvements": tips,
            "consistency": {"on_github_not_on_resume": sorted(gh_skills - resume_skills) if resume_text else [],
                            "on_resume_not_on_github": sorted(s for s in resume_skills if s in
                                                              {"python", "java", "javascript", "c++", "typescript"} and s not in gh_skills)}}


def _plain(s: str) -> str:
    return re.sub(r"[*#_`]+", "", s).strip()


def analyze_linkedin(text: str, resume_text: str = "", lang: str = "en") -> dict:
    ls, rs = find_skills(text), find_skills(resume_text)
    low = text.lower()
    tips = []
    if "about" not in low and len(text.split()) < 120:
        tips.append({"title": "Add an About section", "advice": "Write 3-4 lines: who you are, what you build, what role you want."})
    if not any(k in low for k in ("project", "intern", "experience")):
        tips.append({"title": "Add Experience or Projects", "advice": "Add 2-3 short bullets for each project or internship."})
    data = llm.ask_json(
        'Give exactly 3 improvement tips for this LinkedIn profile text as JSON {"tips":[{"title":"max 5 words","advice":"max 25 words"}]}. '
        "Plain text only, no markdown. Do NOT invent achievements, numbers, certifications or skills the person does not have; "
        f"only tell them what to add or reword. {llm.lang_rule(lang)} (keep JSON keys in English)", text[:3500], max_tokens=350)
    for t in (data or {}).get("tips", [])[:3]:
        if isinstance(t, dict) and t.get("title") and t.get("advice"):
            tips.append({"title": _plain(str(t["title"])), "advice": _plain(str(t["advice"]))})
    return {"missing_on_linkedin": sorted(rs - ls), "only_on_linkedin": sorted(ls - rs),
            "linkedin_skills": sorted(ls), "tips": tips, "warning": llm.last_error()}
