import io

from docx import Document

from app import export, interview, jobs, parsing, rewrite
from app.models import InterviewSession, Student

P = {"name": "Jess", "email": "j@x.com", "phone": "+91 99999 99999", "summary": "", "education": ["B.Tech"],
     "skills": ["Python"], "projects": [{"title": "Bot", "bullets": ["Built a bot with Python", "Hosted at https://bot.streamlit.app"]}],
     "experience": [], "certifications": [],
     "links": {"github": "github.com/jess", "linkedin": "", "all": ["https://github.com/jess", "mailto:j@x.com"]},
     "sections_found": ["education", "skills", "projects"]}


def test_html_links_clickable():
    h = export.render_html(P, "tech")
    assert 'href="mailto:j@x.com"' in h and 'href="https://github.com/jess"' in h
    assert 'href="https://bot.streamlit.app"' in h  # link inside a bullet


def test_docx_has_hyperlinks_and_preview():
    d = Document(io.BytesIO(export.to_docx(P, "fresher", pages=1)))
    rels = [r.target_ref for r in d.part.rels.values() if r.reltype.endswith("/hyperlink")]
    assert "mailto:j@x.com" in rels and "https://bot.streamlit.app" in rels
    assert "box-shadow" in export.render_html(P, "fresher", preview=True)


def test_extract_links_from_docx():
    from app.parsing import extract_links
    d = Document(); par = d.add_paragraph()
    export._add_link(par, "https://github.com/abc", "GitHub")
    buf = io.BytesIO(); d.save(buf)
    assert extract_links("a.docx", buf.getvalue()) == ["https://github.com/abc"]
    assert parsing.merge_links({"links": {}}, ["https://github.com/abc"])["links"]["github"].endswith("abc")


def test_instruction_edits_without_ai_and_guard():
    ch, note, _ = rewrite.propose_from_instruction(P, "Add skills: Docker, Git\nAdd certification: Google Data Analytics\nadd project: Placement Bot - helps students practise using React and FastAPI", "en")
    assert [c["op"]["op"] for c in ch] == ["add_skills", "add_certification", "add_project"]
    assert rewrite.apply_changes(P, ch, []) == P  # nothing approved -> unchanged
    new = rewrite.apply_changes(P, ch, [c["id"] for c in ch])
    assert "Docker" in new["skills"] and new["projects"][-1]["title"] == "Placement Bot" and "projects" in new["sections_found"]
    assert rewrite.propose_from_instruction(P, "make it amazing", "en")[0] == []  # no invention


def test_remove_and_rewrite_ops():
    ch = [{"id": "a", "op": {"op": "remove_bullet", "section": "projects", "item": 0, "bullet": 1}},
          {"id": "b", "op": {"op": "rewrite_bullet", "section": "projects", "item": 0, "bullet": 0, "text": "Developed a bot"}}]
    new = rewrite.apply_changes(P, ch, ["a", "b"])
    assert new["projects"][0]["bullets"] == ["Developed a bot"]


def test_original_docx_edited_in_place():
    d = Document(); d.add_paragraph("PROJECTS"); d.add_paragraph("• Worked on a chatbot for students")
    buf = io.BytesIO(); d.save(buf)
    orig = {"summary": "", "skills": [], "projects": [{"title": "", "bullets": ["Worked on a chatbot for students"]}], "experience": []}
    new = {**orig, "projects": [{"title": "", "bullets": ["Developed a chatbot for students"]}]}
    out, notes = export.edit_original_docx(buf.getvalue(), orig, new)
    assert any("Developed a chatbot" in p.text for p in Document(io.BytesIO(out)).paragraphs) and notes == []


def test_resume_interview_mode(db):
    s = Student(name="T"); db.add(s); db.commit()
    sess = InterviewSession(student_id=s.id, mode="resume"); db.add(sess); db.commit()
    sess.plan = interview.build_plan(db, sess, P); db.commit()
    q1 = interview.next_question(db, sess)
    assert "Bot" in q1["question"] and q1["source"] == "resume"
    ids = {q1["id"]}
    while (q := interview.next_question(db, sess, 2, q1["topic"])):
        assert q["id"] not in ids; ids.add(q["id"])
    assert len(ids) >= 3


def test_region_filter():
    assert jobs._region_ok({"source": "x", "location": "Remote - Worldwide"})
    assert not jobs._region_ok({"source": "arbeitnow", "location": "Nürnberg"})
    assert jobs._region_ok({"source": "adzuna", "location": "Pune, Maharashtra"})
