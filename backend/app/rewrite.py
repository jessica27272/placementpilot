"""Resume changes = PROPOSE -> user approves -> APPLY. Never auto-applies.
Two sources of proposals: (1) weak-bullet fixes by the AI, (2) the user's own instructions
('add skills: Docker', 'add project: ...'). Guard: new numbers/skills are only allowed if they
already exist in the resume or were written by the user in their instruction."""
import copy
import difflib
import re

from . import llm
from .ats import weak_bullets
from .parsing import parse_resume, resume_to_text, restructure_with_llm
from .skills import find_skills

VERB_MAP = [(r"^responsible for ", "Managed "), (r"^worked on ", "Developed "), (r"^helped (to )?", "Supported "),
            (r"^involved in ", "Contributed to "), (r"^assisted (in |with )?", "Supported "),
            (r"^tasked with ", "Handled "), (r"^participated in ", "Contributed to ")]


def _numbers(s: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", s))


def is_safe(before: str, after: str) -> bool:
    """Reject rewrites that smuggle in new facts (numbers or skills)."""
    return _numbers(after) <= _numbers(before) and find_skills(after) <= find_skills(before)


def diff_ops(a: str, b: str) -> list[list[str]]:
    """Word-level diff -> [["same"|"del"|"add", text], ...] for the UI."""
    aw, bw = a.split(), b.split()
    ops = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, aw, bw).get_opcodes():
        if tag == "equal":
            ops.append(["same", " ".join(aw[i1:i2])])
        else:
            if i2 > i1:
                ops.append(["del", " ".join(aw[i1:i2])])
            if j2 > j1:
                ops.append(["add", " ".join(bw[j1:j2])])
    return ops


def _rule_rewrite(t: str) -> str:
    for rx, rep in VERB_MAP:
        if re.match(rx, t, re.I):
            rest = re.sub(rx, "", t, flags=re.I)
            return rep + rest[:1].lower() + rest[1:]
    return t


def _llm_rewrite_batch(texts: list[str]) -> list[str] | None:
    """ONE model call for all bullets (much faster than one call per bullet)."""
    numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(texts))
    system = ("You improve resume bullets. For EACH numbered bullet: start with a strong action verb, keep it one line, "
              "NEVER add numbers, tools, skills, companies or results that are not in the original. "
              'Return JSON {"after": ["rewritten 1", "rewritten 2", ...]} with exactly the same number of items, same order.')
    data = llm.ask_json(system, numbered, max_tokens=700)
    arr = (data or {}).get("after")
    return arr if isinstance(arr, list) and len(arr) == len(texts) and all(isinstance(x, str) for x in arr) else None


def propose_changes(parsed: dict, lang: str = "en") -> list[dict]:
    changes: list[dict] = []
    if len(parsed.get("sections_found", [])) < 3:  # informal resume -> propose standard structure
        original = resume_to_text(parsed) or ""
        new_text = restructure_with_llm(original, lang)
        if new_text and is_safe(original, new_text):
            return [{"id": "s1", "section": "__structure__", "item": 0, "bullet": 0, "before": original,
                     "after": new_text, "reason": "Convert into standard sections (same facts, new structure).",
                     "needs_info": "", "diff": diff_ops(original, new_text)}]
    weak = weak_bullets(parsed)[:8]
    afters = _llm_rewrite_batch([w["text"] for w in weak]) if weak else None
    for i, wb in enumerate(weak, 1):
        before = wb["text"]
        after = (afters[i - 1] if afters else None) or _rule_rewrite(before)
        if not after or not is_safe(before, after):
            after = _rule_rewrite(before)
        needs = ""
        if any("measurable" in p for p in wb["problems"]):
            needs = "Do you have a real number for this (users, records, % faster)? Tell me in the instruction box - I won't guess."
        if after.strip() == before.strip() and not needs:
            continue
        changes.append({"id": f"c{i}", "section": wb["section"], "item": wb["item"], "bullet": wb["bullet"],
                        "before": before, "after": after, "reason": "; ".join(wb["problems"]),
                        "needs_info": needs, "diff": diff_ops(before, after)})
    return changes


# ---------------- user instructions ----------------
def resume_view(p: dict) -> str:
    L = [f"SUMMARY: {p.get('summary', '')}", f"SKILLS: {', '.join(p.get('skills', []))}"]
    for sec in ("projects", "experience"):
        L.append(sec.upper() + ":")
        for i, it in enumerate(p.get(sec, [])):
            L.append(f" [{i}] {it.get('title', '')}")
            L += [f"    ({j}) {b}" for j, b in enumerate(it.get("bullets", []))]
    L.append("CERTIFICATIONS: " + "; ".join(p.get("certifications", [])))
    return "\n".join(L)


OPS_SYSTEM = """You edit a resume ONLY as the user instructs. Use ONLY facts from the instruction or the resume.
Never invent numbers, skills, companies or results. Return JSON {"ops":[...]} where each op is one of:
{"op":"add_skills","skills":["..."]}  {"op":"remove_skills","skills":["..."]}
{"op":"add_project","title":"...","bullets":["..."]}  {"op":"add_experience","title":"...","bullets":["..."]}
{"op":"add_certification","text":"..."}  {"op":"set_summary","text":"..."}
{"op":"rewrite_bullet","section":"projects|experience","item":0,"bullet":0,"text":"..."}
{"op":"add_bullet","section":"projects|experience","item":0,"text":"..."}
{"op":"remove_bullet","section":"projects|experience","item":0,"bullet":0}
{"op":"remove_item","section":"projects|experience","item":0}
If you need facts the user did not give (e.g. a metric), return {"ops":[],"ask":"what you need"}."""


def _rule_ops(instruction: str) -> list[dict]:
    """Works without any AI model for the common instructions."""
    ops = []
    for line in instruction.splitlines():
        line = line.strip()
        if m := re.search(r"add\s+(?:these\s+|my\s+)?skills?\s*[:\-]?\s*(.+)", line, re.I):
            sk = [x.strip(" .") for x in re.split(r",|;|\band\b", m.group(1)) if x.strip(" .")]
            ops.append({"op": "add_skills", "skills": sk[:12]})
        elif m := re.search(r"add\s+(?:a\s+)?certifications?\s*[:\-]?\s*(.+)", line, re.I):
            ops.append({"op": "add_certification", "text": m.group(1).strip()})
        elif m := re.search(r"summary\s*(?:to|as|[:\-])\s*(.+)", line, re.I):
            ops.append({"op": "set_summary", "text": m.group(1).strip()})
        elif m := re.search(r"add\s+(?:a\s+|my\s+)?(project|experience)\s*[:\-]?\s*(.+)", line, re.I):
            kind, desc = m.group(1).lower(), m.group(2).strip()
            parts = re.split(r"\s[-–—]\s|:\s", desc, maxsplit=1)
            title, rest = (parts[0], parts[1]) if len(parts) == 2 else (" ".join(desc.split()[:4]), desc)
            bullets = [x.strip().rstrip(".") for x in re.split(r"(?<=[.!?])\s+", rest) if len(x.split()) >= 3][:3] or [rest]
            ops.append({"op": f"add_{kind}", "title": title.strip(), "bullets": bullets})
    return ops


def _clean_op(op: dict, p: dict, facts: str) -> dict | None:
    """Validate an op from the AI: right shape, valid indexes, and no invented facts."""
    k = op.get("op")
    lf = facts.lower()
    txt_ok = lambda t: isinstance(t, str) and t.strip() and is_safe(facts, t)
    try:
        if k in ("add_skills", "remove_skills"):
            sk = [x.strip() for x in op.get("skills", []) if isinstance(x, str) and x.strip()]
            sk = [x for x in sk if x.lower() in lf] if k == "add_skills" else sk
            return {"op": k, "skills": sk} if sk else None
        if k in ("add_project", "add_experience"):
            b = [x for x in op.get("bullets", []) if txt_ok(x)]
            return {"op": k, "title": str(op.get("title", "")).strip(), "bullets": b} if op.get("title") else None
        if k in ("add_certification", "set_summary"):
            return {"op": k, "text": op["text"].strip()} if txt_ok(op.get("text")) else None
        sec, i = op.get("section"), int(op.get("item", -1))
        if sec in ("projects", "experience") and 0 <= i < len(p.get(sec, [])):
            if k == "remove_item":
                return {"op": k, "section": sec, "item": i}
            if k == "add_bullet" and txt_ok(op.get("text")):
                return {"op": k, "section": sec, "item": i, "text": op["text"].strip()}
            j = int(op.get("bullet", -1))
            if 0 <= j < len(p[sec][i]["bullets"]):
                if k == "remove_bullet":
                    return {"op": k, "section": sec, "item": i, "bullet": j}
                if k == "rewrite_bullet" and txt_ok(op.get("text")):
                    return {"op": k, "section": sec, "item": i, "bullet": j, "text": op["text"].strip()}
    except (TypeError, ValueError, KeyError, AttributeError):
        pass
    return None


def _describe(op: dict, p: dict) -> tuple[str, str, str]:
    k = op["op"]
    if k == "add_skills":
        return "skills", "", ", ".join(op["skills"])
    if k == "remove_skills":
        return "skills", ", ".join(op["skills"]), "(removed)"
    if k in ("add_project", "add_experience"):
        return k[4:] + "s", "", op["title"] + "\n" + "\n".join("- " + b for b in op["bullets"])
    if k == "add_certification":
        return "certifications", "", op["text"]
    if k == "set_summary":
        return "summary", p.get("summary", ""), op["text"]
    it = p[op["section"]][op["item"]]
    if k == "add_bullet":
        return op["section"], "", op["text"]
    if k == "rewrite_bullet":
        return op["section"], it["bullets"][op["bullet"]], op["text"]
    if k == "remove_bullet":
        return op["section"], it["bullets"][op["bullet"]], "(removed)"
    return op["section"], it.get("title", "") + " " + " ".join(it["bullets"]), "(removed)"


def propose_from_instruction(parsed: dict, instruction: str, lang: str = "en"):
    """Returns (changes, note, warning). `note` explains when nothing could be done."""
    facts = resume_to_text(parsed) + " " + instruction
    data = llm.ask_json(OPS_SYSTEM, f"RESUME:\n{resume_view(parsed)}\n\nINSTRUCTION: {instruction}", max_tokens=700)
    warn = llm.last_error()
    raw = (data or {}).get("ops") if isinstance((data or {}).get("ops"), list) else []
    ops = [c for o in raw if isinstance(o, dict) and (c := _clean_op(o, parsed, facts))]
    ops = ops or [c for o in _rule_ops(instruction) if (c := _clean_op(o, parsed, facts))]
    changes = []
    for i, op in enumerate(ops, 1):
        sec, before, after = _describe(op, parsed)
        changes.append({"id": f"i{i}", "section": sec, "op": op, "before": before, "after": after,
                        "reason": "From your instruction", "needs_info": "", "diff": diff_ops(before, after)})
    note = None
    if not changes:
        note = (data or {}).get("ask") or ("I could not turn that into a safe change. Give the facts yourself, e.g. "
                "'add skills: Docker, Git' or 'add project: Name - what it does and what you used'.")
    return changes, note, warn


# ---------------- apply ----------------
def _items(text: str, default_title: str, default_bullets: list[str]):
    if not text:
        return default_title, default_bullets
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return (lines[0] if lines else default_title), [l.lstrip("-• ").strip() for l in lines[1:]]


def _refresh_sections(p: dict) -> dict:
    p["sections_found"] = [k for k in ("summary", "education", "skills", "projects", "experience", "certifications") if p.get(k)]
    return p


def apply_changes(parsed: dict, changes: list[dict], approved_ids: list[str], edits: dict | None = None) -> dict:
    """Apply ONLY the approved ids. `edits` lets the user override the proposed text."""
    edits = edits or {}
    new = copy.deepcopy(parsed)
    removals = []
    for c in changes:
        if c["id"] not in approved_ids:
            continue
        text = edits.get(c["id"])
        if "op" in c:
            op = c["op"]
            k = op["op"]
            if k.startswith("remove_"):
                removals.append(op)
            elif k == "add_skills":
                have = {s.lower() for s in new.setdefault("skills", [])}
                for s in ([x.strip() for x in text.split(",") if x.strip()] if text else op["skills"]):
                    if s.lower() not in have:
                        new["skills"].append(s)
            elif k in ("add_project", "add_experience"):
                title, bullets = _items(text, op["title"], op["bullets"])
                new.setdefault(k[4:] + "s", []).append({"title": title, "bullets": bullets})
            elif k == "add_certification":
                new.setdefault("certifications", []).append(text or op["text"])
            elif k == "set_summary":
                new["summary"] = text or op["text"]
            elif k == "rewrite_bullet":
                new[op["section"]][op["item"]]["bullets"][op["bullet"]] = text or op["text"]
            elif k == "add_bullet":
                new[op["section"]][op["item"]]["bullets"].append(text or op["text"])
            continue
        text = text if text is not None else c["after"]
        if c["section"] == "__structure__":
            fresh = parse_resume(text)
            fresh["links"]["all"] = parsed.get("links", {}).get("all", [])
            for key in ("github", "linkedin"):
                fresh["links"][key] = fresh["links"].get(key) or parsed.get("links", {}).get(key, "")
            return fresh
        if c["section"] == "summary":
            new["summary"] = text
        else:
            try:
                new[c["section"]][c["item"]]["bullets"][c["bullet"]] = text
            except (KeyError, IndexError):
                continue
    for op in sorted([o for o in removals if o["op"] == "remove_bullet"], key=lambda o: (o["item"], o["bullet"]), reverse=True):
        del new[op["section"]][op["item"]]["bullets"][op["bullet"]]
    for op in sorted([o for o in removals if o["op"] == "remove_item"], key=lambda o: o["item"], reverse=True):
        del new[op["section"]][op["item"]]
    for op in [o for o in removals if o["op"] == "remove_skills"]:
        gone = {s.lower() for s in op["skills"]}
        new["skills"] = [s for s in new.get("skills", []) if s.lower() not in gone]
    return _refresh_sections(new)
