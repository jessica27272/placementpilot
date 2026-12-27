"""RAG over the question bank + study notes using ChromaDB (local, persistent).
Chroma runs embedded in the backend (volume-mounted) - no separate server to keep in sync.
If Chroma/embeddings are unavailable we fall back to keyword ranking so the app still works."""
import json
import re
from pathlib import Path

from .config import settings
from .matching import embed

DATA = Path(__file__).parent / "data"
_client = None
_chroma_ok = True


def bank() -> list[dict]:
    return json.loads((DATA / "question_bank.json").read_text("utf-8"))


def companies() -> dict:
    return json.loads((DATA / "companies.json").read_text("utf-8"))


def courses() -> dict:
    return json.loads((DATA / "courses.json").read_text("utf-8"))


def notes() -> dict[str, str]:
    return {p.stem.replace("_", " "): p.read_text("utf-8") for p in (DATA / "notes").glob("*.md")}


def _col(name):
    global _client
    import chromadb
    if _client is None:
        _client = chromadb.PersistentClient(path=settings.chroma_path)
    return _client.get_or_create_collection(name, metadata={"hnsw:space": "cosine"})


def index_all() -> bool:
    """Embed question bank + notes into Chroma (idempotent upsert)."""
    global _chroma_ok
    try:
        qs = bank()
        vecs = embed([f"{q['topic']}. {q['question']}" for q in qs])
        if vecs is None:
            raise RuntimeError("embeddings unavailable")
        _col("questions").upsert(ids=[q["id"] for q in qs], embeddings=vecs.tolist(),
                                 documents=[q["question"] for q in qs],
                                 metadatas=[{"type": q["type"], "subject": q["subject"]} for q in qs])
        nt = notes()
        nv = embed(list(nt.values()))
        _col("notes").upsert(ids=[k for k in nt], embeddings=nv.tolist(), documents=list(nt.values()),
                             metadatas=[{"skill": k} for k in nt])
        return True
    except Exception:
        _chroma_ok = False
        return False


def _kw_rank(text: str, items: list[dict], fields) -> list[dict]:
    words = set(re.findall(r"\w+", text.lower()))
    def score(it):
        return len(words & set(re.findall(r"\w+", " ".join(str(it[f]) for f in fields).lower())))
    return sorted(items, key=score, reverse=True)


def query_questions(text: str, qtype: str | None = None, subject: str | None = None, n: int = 8) -> list[dict]:
    """Retrieve bank questions most relevant to `text` (a weak topic, a JD skill, a subject)."""
    items = {q["id"]: q for q in bank() if (not qtype or q["type"] == qtype) and (not subject or q["subject"] == subject)}
    if not items:
        return []
    if _chroma_ok:
        try:
            vec = embed([text])
            if vec is not None:
                conds = [{"type": qtype}] if qtype else []
                conds += [{"subject": subject}] if subject else []
                where = None if not conds else conds[0] if len(conds) == 1 else {"$and": conds}
                res = _col("questions").query(query_embeddings=vec.tolist(), n_results=min(n, len(items)), where=where)
                got = [items[i] for i in res["ids"][0] if i in items]
                if got:
                    return got
        except Exception:
            pass
    return _kw_rank(text, list(items.values()), ("topic", "question", "subject"))[:n]


def query_notes(skill: str) -> str:
    nt = notes()
    if skill in nt:
        return nt[skill]
    try:
        vec = embed([skill])
        if _chroma_ok and vec is not None:
            res = _col("notes").query(query_embeddings=vec.tolist(), n_results=1)
            return res["documents"][0][0] if res["documents"][0] else ""
    except Exception:
        pass
    ranked = _kw_rank(skill, [{"k": k, "v": v} for k, v in nt.items()], ("k", "v"))
    return ranked[0]["v"] if ranked and set(re.findall(r"\w+", skill.lower())) & set(re.findall(r"\w+", ranked[0]["v"].lower())) else ""
