"""Export the (approved) resume: HTML preview, PDF, DOCX - with CLICKABLE links.
Also edits the user's ORIGINAL .docx in place so the look stays exactly the same."""
import io
import re
from urllib.parse import urlparse

from jinja2 import Environment
from markupsafe import Markup, escape

TEMPLATES = {
    "fresher": {"order": ["summary", "education", "skills", "projects", "experience", "certifications"], "accent": "#1f4e79"},
    "tech": {"order": ["summary", "skills", "projects", "experience", "education", "certifications"], "accent": "#0f766e"},
    "internship": {"order": ["education", "skills", "projects", "experience", "certifications", "summary"], "accent": "#7c3aed"},
    "ats_plain": {"order": ["summary", "skills", "experience", "projects", "education", "certifications"], "accent": "#000000"},
}
TITLES = {"summary": "Summary", "education": "Education", "skills": "Skills", "projects": "Projects",
          "experience": "Experience", "certifications": "Certifications"}
URL_RE = re.compile(r"(https?://[^\s<>\"']+|(?:www\.)?(?:github|linkedin)\.com/[^\s<>\"',;)]+|[\w.+-]+@[\w-]+\.[\w.-]+)")


def href(u: str) -> str:
    u = u.strip().rstrip(".,;)")
    if re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.-]+", u):
        return "mailto:" + u
    return u if re.match(r"(https?|mailto|tel):", u, re.I) else "https://" + u


def linkify(text: str) -> Markup:
    """Escape text and turn URLs / emails into <a> links (these become clickable PDF links)."""
    out, last = [], 0
    for m in URL_RE.finditer(text or ""):
        raw = m.group(0).rstrip(".,;)")
        out += [escape(text[last:m.start()]), Markup(f'<a href="{escape(href(raw))}">{escape(raw)}</a>')]
        last = m.start() + len(raw)
    out.append(escape(text[last:]))
    return Markup("").join(out)


def _label(url: str) -> str:
    h = urlparse(url if "//" in url else "//" + url).netloc.lower().replace("www.", "")
    return {"github.com": "GitHub", "linkedin.com": "LinkedIn"}.get(h, h or url)


def contact_items(p: dict) -> list[tuple[str, str]]:
    """[(label, url)] for the header line: email, phone, GitHub, LinkedIn + other real links from the original."""
    items, used = [], set()
    def add(label, url):
        key = re.sub(r"^https?://(www\.)?|/$", "", url.lower())
        if url and key not in used:
            used.add(key)
            items.append((label, url))
    if p.get("email"):
        add(p["email"], "mailto:" + p["email"])
    if p.get("phone"):
        items.append((p["phone"], ""))
    links = p.get("links", {})
    for key in ("github", "linkedin"):
        if links.get(key):
            add(_label(links[key]), href(links[key]))
    for u in links.get("all", []):
        if not u.lower().startswith(("mailto:", "tel:")) and len(items) < 7:
            add(_label(u), href(u))
    return items


env = Environment(autoescape=True)
env.filters["linkify"] = linkify
HTML = env.from_string("""<html><head><meta charset="utf-8"><style>
@page{size:A4;margin:{{m}}mm} body{font-family:'DejaVu Sans',Arial,sans-serif;font-size:{{fs}}pt;color:#111;margin:0}
h1{margin:0;font-size:{{fs*2}}pt;color:{{accent}}} h2{border-bottom:1.5px solid {{accent}};color:{{accent}};
font-size:{{fs+1}}pt;margin:{{gap}}px 0 3px;text-transform:uppercase} ul{margin:2px 0 3px 18px;padding:0} li{margin:1px 0}
.t{font-weight:bold;margin-top:3px} a{color:#0b57d0;text-decoration:underline} p{margin:2px 0}
{% if preview %}html{background:#e5e7eb} .page{background:#fff;width:210mm;min-height:297mm;margin:14px auto;padding:{{m}}mm;
box-sizing:border-box;box-shadow:0 2px 12px rgba(0,0,0,.2)}{% endif %}</style></head><body>{% if preview %}<div class="page">{% endif %}
<h1>{{p.name}}</h1><div>{% for label, url in contact %}{% if not loop.first %} | {% endif %}{% if url %}<a href="{{url}}">{{label}}</a>{% else %}{{label}}{% endif %}{% endfor %}</div>
{% for sec in order %}{% if p.get(sec) %}<h2>{{titles[sec]}}</h2>
{% if sec=='summary' %}<p>{{p.summary|linkify}}</p>
{% elif sec=='skills' %}<p>{{ p.skills|join(', ') }}</p>
{% elif sec in ('projects','experience') %}{% for it in p[sec] %}<div class="t">{{it.title|linkify}}</div>
<ul>{% for b in it.bullets %}<li>{{b|linkify}}</li>{% endfor %}</ul>{% endfor %}
{% else %}<ul>{% for l in p[sec] %}<li>{{l|linkify}}</li>{% endfor %}</ul>{% endif %}{% endif %}{% endfor %}
{% if preview %}</div>{% endif %}</body></html>""")


def render_html(p: dict, template: str = "fresher", pages: int = 2, preview: bool = False) -> str:
    t = TEMPLATES.get(template, TEMPLATES["fresher"])
    fs, m, gap = (8.8, 9, 7) if pages == 1 else (10, 14, 11)  # 1-page mode = tighter fonts/margins
    return HTML.render(p=p, order=t["order"], accent=t["accent"], titles=TITLES, contact=contact_items(p),
                       fs=fs, m=m, gap=gap, preview=preview)


def page_count(p: dict, template: str, pages: int) -> int | None:
    try:
        from weasyprint import HTML as WP
        return len(WP(string=render_html(p, template, pages)).render().pages)
    except Exception:
        return None


def to_pdf(p: dict, template: str, pages: int = 2) -> bytes:
    from weasyprint import HTML as WP  # imported lazily: needs system libs (installed in Docker)
    return WP(string=render_html(p, template, pages)).write_pdf()  # <a href> become clickable PDF links


# ---------- DOCX ----------
def _add_link(par, url: str, text: str):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    rid = par.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rid)
    r, rpr = OxmlElement("w:r"), OxmlElement("w:rPr")
    col, u = OxmlElement("w:color"), OxmlElement("w:u")
    col.set(qn("w:val"), "0563C1")
    u.set(qn("w:val"), "single")
    rpr.append(col)
    rpr.append(u)
    r.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    t.set(qn("xml:space"), "preserve")
    r.append(t)
    h.append(r)
    par._p.append(h)


def _linked_text(par, text: str):
    last = 0
    for m in URL_RE.finditer(text or ""):
        raw = m.group(0).rstrip(".,;)")
        par.add_run(text[last:m.start()])
        _add_link(par, href(raw), raw)
        last = m.start() + len(raw)
    par.add_run((text or "")[last:])


def to_docx(p: dict, template: str, pages: int = 2) -> bytes:
    from docx import Document
    from docx.shared import Mm, Pt, RGBColor
    t = TEMPLATES.get(template, TEMPLATES["fresher"])
    doc = Document()
    doc.styles["Normal"].font.size = Pt(9.5 if pages == 1 else 10.5)
    for s in doc.sections:
        s.left_margin = s.right_margin = Mm(11 if pages == 1 else 16)
        s.top_margin = s.bottom_margin = Mm(9 if pages == 1 else 14)
    h = doc.add_heading(p.get("name") or "Resume", 0)
    h.runs[0].font.color.rgb = RGBColor.from_string(t["accent"].lstrip("#").upper()) if template != "ats_plain" else RGBColor(0, 0, 0)
    par = doc.add_paragraph()
    for i, (label, url) in enumerate(contact_items(p)):
        if i:
            par.add_run(" | ")
        _add_link(par, url, label) if url else par.add_run(label)
    for sec in t["order"]:
        if not p.get(sec):
            continue
        doc.add_heading(TITLES[sec], 2)
        if sec == "summary":
            _linked_text(doc.add_paragraph(), p["summary"])
        elif sec == "skills":
            doc.add_paragraph(", ".join(p["skills"]))
        elif sec in ("projects", "experience"):
            for it in p[sec]:
                if it.get("title"):
                    _linked_text(doc.add_paragraph(), it["title"])
                    doc.paragraphs[-1].runs[0].bold = True if doc.paragraphs[-1].runs else None
                for b in it.get("bullets", []):
                    _linked_text(doc.add_paragraph(style="List Bullet"), b)
        else:
            for l in p[sec]:
                _linked_text(doc.add_paragraph(style="List Bullet"), l)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------- keep the ORIGINAL look (DOCX uploads only) ----------
def _n(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"^\W+", "", s or "")).strip().lower()


def edit_original_docx(orig_bytes: bytes, orig: dict, new: dict) -> tuple[bytes, list[str]]:
    """Replace edited text INSIDE the user's own Word file (fonts, layout, links stay identical).
    New items that have no place in the original layout are listed in `notes`."""
    from docx import Document
    doc = Document(io.BytesIO(orig_bytes))
    pairs, notes = [], []
    if orig.get("summary") and new.get("summary") != orig["summary"]:
        pairs.append((orig["summary"], new.get("summary", "")))
    for sec in ("projects", "experience"):
        for i, item in enumerate(orig.get(sec, [])):
            if i >= len(new.get(sec, [])):
                notes.append(f"A removed {sec[:-1]} ('{item.get('title', '')}') is still in the original file - delete it by hand.")
                continue
            nb = new[sec][i].get("bullets", [])
            for j, b in enumerate(item.get("bullets", [])):
                if j < len(nb) and nb[j] != b:
                    pairs.append((b, nb[j]))
            if len(nb) > len(item.get("bullets", [])):
                notes.append(f"New bullet(s) in '{item.get('title', '')}' could not be placed - add them by hand.")
        if len(new.get(sec, [])) > len(orig.get(sec, [])):
            notes.append(f"New {sec} you added are not in the file - use a template export for them.")
    if set(map(str.lower, new.get("skills", []))) != set(map(str.lower, orig.get("skills", []))):
        notes.append("Skills changed - update your Skills line in Word (or use a template export).")
    paras = list(doc.paragraphs) + [p for t in doc.tables for r in t.rows for c in r.cells for p in c.paragraphs]
    for old, newt in pairs:
        hit = next((p for p in paras if _n(p.text) == _n(old)), None)
        if not hit:
            notes.append(f"Could not find this line in the Word file: '{old[:50]}...'")
            continue
        marker = re.match(r"^\W+", hit.text)
        text = (marker.group(0) if marker else "") + newt
        if hit.runs:
            hit.runs[0].text = text
            for r in hit.runs[1:]:
                r.text = ""
        else:
            hit.text = text
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue(), notes
