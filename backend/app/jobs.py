"""Live jobs from FREE public APIs (no scraping). Sources are fetched IN PARALLEL (fast), each fails
independently, and results are cached 30 min. India-friendly: Adzuna/Jooble (free keys) are India-aware;
the others are global remote boards, so only India/remote/worldwide jobs are kept."""
import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote_plus

import httpx

from .config import settings

_CACHE: dict[str, tuple[float, object]] = {}
TTL = 30 * 60
UA = {"User-Agent": "PlacementPilot-College-Project/1.0"}
TIMEOUT = 8
REGION_FILTER = True  # set False to see jobs from every country
_OK_LOC = re.compile(r"india|remote|anywhere|worldwide|global|apac|asia|work from home|wfh|bengaluru|bangalore|"
                     r"mumbai|delhi|gurgaon|gurugram|noida|hyderabad|chennai|pune|kolkata|ahmedabad", re.I)


def _strip(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def _job(source, title, company, location, url, desc, ext_id=None):
    jid = f"{source}:{ext_id or hashlib.md5((str(title) + str(company) + str(url)).encode()).hexdigest()[:12]}"
    return {"id": jid, "title": title or "", "company": company or "", "location": location or "",
            "url": url or "", "source": source, "description": _strip(desc)[:3000]}


def _terms_ok(q: str, *fields) -> bool:
    words = [w for w in re.findall(r"\w+", q.lower()) if len(w) > 2]
    blob = " ".join(fields).lower()
    return not words or any(w in blob for w in words)


def _get_json(url, **kw):
    r = httpx.get(url, timeout=TIMEOUT, headers=UA, **kw)
    r.raise_for_status()
    if "json" not in r.headers.get("content-type", ""):
        raise ValueError("site returned a non-JSON page (usually busy or rate-limited)")
    return r.json()


def _remotive(q, loc):
    return [_job("remotive", j["title"], j["company_name"], j["candidate_required_location"], j["url"], j["description"], j["id"])
            for j in _get_json("https://remotive.com/api/remote-jobs", params={"search": q, "limit": 25}).get("jobs", [])]


def _arbeitnow(q, loc):
    return [_job("arbeitnow", j["title"], j["company_name"], j["location"], j["url"], j["description"], j["slug"])
            for j in _get_json("https://www.arbeitnow.com/api/job-board-api").get("data", [])
            if _terms_ok(q, j["title"], " ".join(j.get("tags", [])))]


def _remoteok(q, loc):
    return [_job("remoteok", j.get("position"), j.get("company"), j.get("location") or "Remote", j.get("url"), j.get("description"), j.get("id"))
            for j in _get_json("https://remoteok.com/api")[1:] if _terms_ok(q, j.get("position", ""), " ".join(j.get("tags", [])))]


def _muse(q, loc):
    params = {"page": 1, **({"api_key": settings.muse_api_key} if settings.muse_api_key else {})}
    return [_job("themuse", j["name"], j["company"]["name"], ", ".join(l["name"] for l in j["locations"]),
                 j["refs"]["landing_page"], j.get("contents"), j["id"])
            for j in _get_json("https://www.themuse.com/api/public/jobs", params=params).get("results", []) if _terms_ok(q, j["name"])]


def _adzuna(q, loc):
    data = _get_json(f"https://api.adzuna.com/v1/api/jobs/{settings.adzuna_country}/search/1",
                     params={"app_id": settings.adzuna_app_id, "app_key": settings.adzuna_app_key, "what": q,
                             "where": loc, "results_per_page": 25})
    return [_job("adzuna", j["title"], j["company"]["display_name"], j["location"]["display_name"], j["redirect_url"], j["description"], j["id"])
            for j in data.get("results", [])]


def _jooble(q, loc):
    r = httpx.post(f"https://jooble.org/api/{settings.jooble_api_key}", json={"keywords": q, "location": loc or "India"}, timeout=TIMEOUT)
    r.raise_for_status()
    return [_job("jooble", j["title"], j.get("company"), j.get("location"), j["link"], j.get("snippet"), j.get("id"))
            for j in r.json().get("jobs", [])]


def _region_ok(j: dict) -> bool:
    # Adzuna/Jooble are already searched for India, so keep them; others must say India/remote/anywhere
    return j["source"] in ("adzuna", "jooble") or not j["location"].strip() or bool(_OK_LOC.search(j["location"]))


def search_links(q: str, loc: str = "") -> list[dict]:
    """Search URLs for sites that forbid scraping: we only build links, the user opens them."""
    slug = re.sub(r"\s+", "-", q.strip().lower()) or "jobs"
    return [
        {"site": "LinkedIn", "url": f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(q)}&location={quote_plus(loc or 'India')}"},
        {"site": "Naukri", "url": f"https://www.naukri.com/{slug}-jobs"},
        {"site": "Indeed", "url": f"https://in.indeed.com/jobs?q={quote_plus(q)}&l={quote_plus(loc)}"},
        {"site": "Internshala", "url": f"https://internshala.com/internships/keywords-{slug}"},
    ]


def fetch_jobs(query: str, location: str = "") -> tuple[list[dict], list[str]]:
    key = f"{query}|{location}".lower()
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1], []
    sources = [("Remotive", _remotive), ("Arbeitnow", _arbeitnow), ("RemoteOK", _remoteok), ("The Muse", _muse)]
    has_india_key = bool((settings.adzuna_app_id and settings.adzuna_app_key) or settings.jooble_api_key)
    if settings.adzuna_app_id and settings.adzuna_app_key:
        sources.append(("Adzuna", _adzuna))
    if settings.jooble_api_key:
        sources.append(("Jooble", _jooble))
    jobs, busy = [], []
    with ThreadPoolExecutor(max_workers=len(sources)) as ex:  # all sources at the same time
        futs = [(name, ex.submit(fn, query, location)) for name, fn in sources]
        for name, f in futs:
            try:
                jobs += f.result(timeout=TIMEOUT + 4)
            except Exception:
                busy.append(name)
    warnings = []
    if busy:
        warnings.append(f"{', '.join(busy)} did not respond (free job sites are sometimes busy). Other sources are shown.")
    seen, uniq = set(), []
    for j in jobs:
        if j["id"] not in seen:
            seen.add(j["id"])
            uniq.append(j)
    if REGION_FILTER:
        kept = [j for j in uniq if _region_ok(j)]
        if not kept and uniq:
            warnings.append("No India/remote matches right now.")
        uniq = kept
    if not has_india_key:
        warnings.append("Tip: most free job boards list foreign or remote jobs. Add a free Adzuna or Jooble key in .env for many more India jobs.")
    if uniq:  # only cache real results so failures are retried
        _CACHE[key] = (time.time(), uniq)
    return uniq, warnings
