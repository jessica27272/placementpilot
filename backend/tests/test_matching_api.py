from fastapi.testclient import TestClient

from app import matching
from app.main import app

import pytest


@pytest.fixture(scope="module")
def client():
    # `with` runs the app lifespan, which creates the SQLite tables for tests
    with TestClient(app) as c:
        yield c
RESUME = b"Asha Rao\nasha@x.com\nSkills\nPython, SQL, Pandas\nProjects\nSales Dashboard\n- Built dashboards with Pandas for 5 regions\nEducation\nB.Tech CSE\n"


def test_match_skill_overlap_works_without_embeddings():
    m = matching.match_one("I know Python and SQL", "Need Python, SQL and Docker")
    assert "docker" in m["missing_skills"] and m["match_pct"] > 0


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_full_resume_flow_and_approval(client):
    sid = client.post("/students", json={"name": "Asha"}).json()["id"]
    up = client.post("/resumes/upload", data={"student_id": sid}, files={"file": ("cv.txt", RESUME)})
    assert up.status_code == 200, up.text
    rid = up.json()["resume_id"]
    assert 0 <= up.json()["ats"]["score"] <= 100
    bad = client.post("/resumes/upload", data={"student_id": sid}, files={"file": ("cv.exe", b"zzz")})
    assert bad.status_code == 400
    assert client.get(f"/resumes/{rid}/export?format=docx").status_code == 200
    # pipeline pauses for approval, then continues (jobs APIs are offline in tests -> graceful warnings)
    r = client.post("/pipeline/start", json={"student_id": sid, "resume_id": rid, "goal": "data_analyst", "always_propose": True}).json()
    assert r["status"] == "awaiting_approval" and r["log"][0]["agent"] == "Orchestrator"
    done = client.post(f"/pipeline/{r['thread_id']}/decision", json={"approved_ids": []}).json()
    assert done["status"] == "done" and done["as_is"] is True


def test_interview_api_memory_flow(client):
    sid = client.post("/students", json={"name": "Bo"}).json()["id"]
    s1 = client.post("/interview/start", json={"student_id": sid, "mode": "technical"}).json()
    q = s1["question"]
    a = client.post(f"/interview/{s1['session_id']}/answer", json={"question_id": q["id"], "answer": "not sure"}).json()
    assert a["memory"]["is_weak"] is True
    s2 = client.post("/interview/start", json={"student_id": sid, "mode": "technical"}).json()
    assert s2["memory_used"] and s2["memory_used"][0]["topic"] == a["memory"]["topic"]
    dash = client.get(f"/dashboard/{sid}").json()
    assert dash["weak_topics"]


def test_instruct_apply_preview_versions(client):
    sid = client.post("/students", json={"name": "Cy"}).json()["id"]
    rid = client.post("/resumes/upload", data={"student_id": sid}, files={"file": ("cv.txt", RESUME)}).json()["resume_id"]
    r = client.post(f"/resumes/{rid}/instruct", json={"instruction": "Add skills: Docker, Git"}).json()
    assert r["changes"] and r["changes"][0]["op"]["op"] == "add_skills"
    assert client.post(f"/resumes/{rid}/apply", json={"changes": r["changes"], "approved_ids": []}).status_code == 400
    new = client.post(f"/resumes/{rid}/apply", json={"changes": r["changes"], "approved_ids": ["i1"]}).json()
    assert new["version"] == 2 and "Docker" in new["parsed"]["skills"]
    assert "Docker" in client.get(f"/resumes/{new['resume_id']}/preview").text
    assert len(client.get(f"/resumes?student_id={sid}").json()) == 2
    assert client.get(f"/resumes/{rid}/suggest".replace("/suggest", "")).status_code == 200
    assert client.post(f"/resumes/{rid}/suggest", json={}).status_code == 200
    s = client.post("/interview/start", json={"student_id": sid, "mode": "resume", "resume_id": new["resume_id"]}).json()
    assert s["question"]["source"] == "resume"
    a = client.post(f"/interview/{s['session_id']}/answer", json={"question_id": s["question"]["id"], "answer": "I built it with python for students"}).json()
    assert a["memory"] is None
