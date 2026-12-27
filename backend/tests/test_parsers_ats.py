from app import ats, parsing, rewrite

SAMPLE = """Jessica Sharma
jessica@example.com | +91 98765 43210 | github.com/jess
Skills
Python, SQL, React, Git
Education
B.Tech CSE, Mody University, 2027
Projects
RAG Resume Chatbot
- Worked on a chatbot using Python and LangChain
- Built an API serving 200 users with FastAPI
"""


def test_extract_txt_and_unsupported():
    text, _ = parsing.extract_text("cv.txt", SAMPLE.encode())
    assert "Jessica" in text
    try:
        parsing.extract_text("cv.exe", b"x")
        assert False
    except ValueError as e:
        assert "Unsupported" in str(e)


def test_extract_html_and_docx(tmp_path):
    t, _ = parsing.extract_text("a.html", b"<html><body><h1>Skills</h1><p>Python</p></body></html>")
    assert "Python" in t
    from docx import Document
    d = Document(); d.add_paragraph("Hello Resume"); p = tmp_path / "a.docx"; d.save(p)
    t, _ = parsing.extract_text("a.docx", p.read_bytes())
    assert "Hello Resume" in t


def test_parse_sections():
    p = parsing.parse_resume(SAMPLE)
    assert p["name"] == "Jessica Sharma" and p["email"] == "jessica@example.com"
    assert {"skills", "education", "projects"} <= set(p["sections_found"])
    assert len(p["projects"][0]["bullets"]) == 2


def test_chunking():
    assert len(parsing.chunk_text("a" * 7000, 3000, 200)) == 3


def test_ats_score_and_weak_bullets():
    p = parsing.parse_resume(SAMPLE)
    r = ats.score_resume(p, SAMPLE)
    assert 0 <= r["score"] <= 100 and "Sections" in r["breakdown"]
    weak = ats.weak_bullets(p)
    assert any("Worked on" in w["text"] for w in weak)


def test_keyword_optimizer():
    out = ats.keyword_optimizer(SAMPLE, "We need Python, Docker and Kubernetes experience")
    assert "docker" in out["missing_skills"] and "python" in out["matched_skills"]


def test_rewrite_never_invents_numbers_or_skills():
    assert rewrite.is_safe("Built API for users", "Built API for users")
    assert not rewrite.is_safe("Built API", "Built API for 10000 users")
    assert not rewrite.is_safe("Built API", "Built API with Kubernetes")


def test_propose_and_apply_only_approved():
    p = parsing.parse_resume(SAMPLE)
    ch = rewrite.propose_changes(p)
    assert ch and all(c["id"] for c in ch)
    untouched = rewrite.apply_changes(p, ch, [])
    assert untouched == p  # nothing approved -> nothing changes
    done = rewrite.apply_changes(p, ch, [ch[0]["id"]])
    assert done != p
