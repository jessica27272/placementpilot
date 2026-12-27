from app import interview, memory
from app.models import InterviewSession, Student


def mk(db):
    s = Student(name="T"); db.add(s); db.commit(); return s


def test_memory_update_and_weak_ranking(db):
    s = mk(db)
    memory.update_weak_topic(db, s.id, "DBMS normalization", 2)   # weak
    memory.update_weak_topic(db, s.id, "OS deadlock", 9)           # strong
    weak = memory.top_weak_topics(db, s.id)
    assert [w.topic for w in weak] == ["dbms normalization"]
    row = memory.update_weak_topic(db, s.id, "dbms normalization", 10)
    assert row.times_tested == 2 and 0.2 < row.confidence_score < 0.8  # EMA blend


def test_demo_scenario_weak_topic_asked_next_session(db):
    """Weak answer on normalization -> new session -> agent asks about normalization first."""
    s = mk(db)
    ev = interview.evaluate("What is normalization?", "it is organizing tables somehow", ["redundancy", "anomal", "1nf", "2nf", "3nf"], "technical")
    assert ev["avg"] < 6
    memory.update_weak_topic(db, s.id, "dbms normalization", ev["avg"])
    sess = InterviewSession(student_id=s.id, mode="technical"); db.add(sess); db.commit()
    sess.plan = interview.build_plan(db, sess); db.commit()
    assert sess.plan[0] == {"topic": "dbms normalization", "source": "memory"}
    q = interview.next_question(db, sess)
    assert "normalization" in q["topic"] and q["source"] == "memory"


def test_followup_difficulty(db):
    s = mk(db)
    sess = InterviewSession(student_id=s.id, mode="technical"); db.add(sess); db.commit()
    sess.plan = [{"topic": "dbms", "source": "bank"}]; db.commit()
    first = interview.next_question(db, sess)
    nxt = interview.next_question(db, sess, last_score=2, last_topic=first["topic"])
    assert nxt["source"] == "followup"


def test_empty_answer_scores_zero():
    assert interview.evaluate("q", "", ["a"], "technical")["avg"] == 0
