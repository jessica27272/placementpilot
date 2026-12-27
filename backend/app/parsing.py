"""Document ingestion: any file -> text -> structured resume dict.
Supports PDF (text + scanned via OCR), DOCX, TXT, MD, HTML and images."""
import io
import re
from pathlib import Path

from . import llm
from .skills import find_skills

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}


# ---------- file -> text ----------
def _ocr_image(img, warnings: list[str]) -> str:
    try:
        import pytesseract
        try:
            return pytesseract.image_to_string(img, lang="eng+hin")
        except Exception:  # Hindi language pack missing -> English only
            return pytesseract.image_to_string(img, lang="eng")
    except Exception as e:
        warnings.append(f"OCR failed ({type(e).__name__}). Install Tesseract or upload a text-based file.")
        return ""


def _pdf(data: bytes, warnings: list[str]) -> str:
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(stream=data, filetype="pdf")
        pages = []
        for page in doc:
            t = page.get_text()
            if len(t.strip()) < 40:  # probably a scanned page -> OCR it
                from PIL import Image
                pix = page.get_pixmap(dpi=200)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                t = _ocr_image(img, warnings)
                warnings.append("A scanned page was read with OCR - please double-check the text.")
            pages.append(t)
        return "\n".join(pages)
    except Exception:
        try:  # second opinion with pdfplumber
            import pdfplumber
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                return "\n".join((p.extract_text() or "") for p in pdf.pages)
        except Exception as e:
            raise ValueError(f"Could not read this PDF ({type(e).__name__}). Is it corrupted or password-protected?")


def _docx(data: bytes) -> str:
    from docx import Document
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(c.text for c in row.cells))
    return "\n".join(parts)


def _html(data: bytes) -> str:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(data.decode("utf-8", "ignore"), "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    return soup.get_text("\n")


def clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r", "")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_text(filename: str, data: bytes) -> tuple[str, list[str]]:
    """Returns (text, warnings). Raises ValueError with a friendly message on bad input."""
    ext = Path(filename or "").suffix.lower()
    warnings: list[str] = []
    if ext == ".pdf":
        text = _pdf(data, warnings)
    elif ext == ".docx":
        text = _docx(data)
    elif ext in (".txt", ".md"):
        text = data.decode("utf-8", "ignore")
    elif ext in (".html", ".htm"):
        text = _html(data)
    elif ext in IMAGE_EXT:
        from PIL import Image
        text = _ocr_image(Image.open(io.BytesIO(data)), warnings)
    else:
        raise ValueError("Unsupported file type. Upload PDF, DOCX, TXT, MD, HTML or an image.")
    return clean(text), warnings


def extract_links(filename: str, data: bytes) -> list[str]:
    """Real hyperlinks stored inside the file (a PDF/DOCX can show 'GitHub' but hide the URL)."""
    ext, urls = Path(filename or "").suffix.lower(), []
    try:
        if ext == ".pdf":
            import fitz
            for page in fitz.open(stream=data, filetype="pdf"):
                urls += [l["uri"] for l in page.get_links() if l.get("uri")]
        elif ext == ".docx":
            from docx import Document
            urls += [r.target_ref for r in Document(io.BytesIO(data)).part.rels.values() if r.reltype.endswith("/hyperlink")]
    except Exception:
        pass
    return list(dict.fromkeys(urls))


def merge_links(parsed: dict, urls: list[str]) -> dict:
    """Fill email/github/linkedin from hidden hyperlinks and keep every link for export."""
    links = parsed.setdefault("links", {})
    links["all"] = list(dict.fromkeys(links.get("all", []) + urls))
    for u in urls:
        if u.lower().startswith("mailto:") and not parsed.get("email"):
            parsed["email"] = u[7:].split("?")[0]
        elif "github.com/" in u.lower() and not links.get("github"):
            links["github"] = u
        elif "linkedin.com/" in u.lower() and not links.get("linkedin"):
            links["linkedin"] = u
    return parsed


# ---------- long documents ----------
def chunk_text(text: str, size: int = 3000, overlap: int = 200) -> list[str]:
    chunks, i = [], 0
    while i < len(text):
        chunks.append(text[i:i + size])
        i += size - overlap
    return chunks


def condense(text: str, lang: str = "en", limit: int = 9000) -> tuple[str, bool]:
    """Very long CVs (e.g. 20 pages): summarise each chunk keeping only facts, then merge.
    Returns (text, was_condensed). Falls back to truncation if no LLM is available."""
    if len(text) <= limit:
        return text, False
    system = ("Extract ONLY facts present in this CV text as compact lines: contact, education, skills, "
              "projects, experience, certifications. Keep numbers exactly. Do NOT invent anything.")
    parts = []
    for ch in chunk_text(text):
        out = llm.ask(system, ch)
        if out is None:
            return text[:limit], True  # fallback: keep the first part
        parts.append(out)
    return clean("\n".join(parts))[:limit], True


# ---------- text -> structured resume ----------
_SECTION_PATTERNS = {
    "summary": r"(professional\s+)?(summary|objective|profile|about( me)?|career objective)",
    "education": r"(education|academic( background| qualifications?)?|qualifications?)",
    "skills": r"((technical|key|core)\s+)?skills|technologies|tech stack|tools",
    "projects": r"((academic|personal|key)\s+)?projects?",
    "experience": r"((work|professional|internship)\s+)?(experience|history)|internships?|employment",
    "certifications": r"certifications?|courses|achievements|awards|licenses?",
}
_COMPILED = {k: re.compile(rf"(?:{v})", re.I) for k, v in _SECTION_PATTERNS.items()}
BULLET = re.compile(r"^\s*([-•*▪●◦‣>]|\d+[.)])\s+")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(\+?\d[\d\s\-()]{8,}\d)")


def _heading(line: str):
    s = line.strip(" :-–—#*_").strip()
    if 2 < len(s) < 35:
        for key, rx in _COMPILED.items():
            if rx.fullmatch(s):
                return key
    return None


def _group(lines: list[str]) -> list[dict]:
    """Group lines of Projects/Experience into [{title, bullets}]."""
    items, cur = [], None
    for l in lines:
        if BULLET.match(l):
            if cur is None:
                cur = {"title": "", "bullets": []}
                items.append(cur)
            cur["bullets"].append(BULLET.sub("", l).strip())
        elif len(l) <= 90 and (cur is None or cur["bullets"]):
            cur = {"title": l, "bullets": []}
            items.append(cur)
        else:  # sentence directly under a title (informal resume) -> treat as a bullet
            if cur is None:
                cur = {"title": "", "bullets": []}
                items.append(cur)
            cur["bullets"].append(l)
    return items


def parse_resume(text: str) -> dict:
    sections = {k: [] for k in _SECTION_PATTERNS}
    pre, cur = [], None
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        key = _heading(s)
        if key:
            cur = key
            continue
        (sections[cur] if cur else pre).append(s)
    name = next((l for l in pre if len(l.split()) <= 5 and not re.search(r"[@\d]", l)), "")
    skills, seen = [], set()
    for l in sections["skills"]:
        l = re.sub(r"^[^:]{2,25}:", "", BULLET.sub("", l))
        for s in re.split(r"[,|;•/]", l):
            s = s.strip()
            if 1 < len(s) < 40 and s.lower() not in seen:
                seen.add(s.lower())
                skills.append(s)
    header = " ".join(pre) + " " + text[:400]
    gh = re.search(r"github\.com/[\w-]+", text, re.I)
    li = re.search(r"linkedin\.com/in/[\w-]+", text, re.I)
    email = EMAIL.search(header)
    phone = PHONE.search(" ".join(pre))
    return {
        "name": name, "email": email.group(0) if email else "", "phone": phone.group(0).strip() if phone else "",
        "links": {"github": gh.group(0) if gh else "", "linkedin": li.group(0) if li else "",
                  "all": list(dict.fromkeys(re.findall(r"https?://[^\s,;)>\]]+", text)))},
        "summary": " ".join(sections["summary"]),
        "education": [BULLET.sub("", l) for l in sections["education"]],
        "skills": skills,
        "projects": _group(sections["projects"]),
        "experience": _group(sections["experience"]),
        "certifications": [BULLET.sub("", l) for l in sections["certifications"]],
        "sections_found": [k for k, v in sections.items() if v],
    }


def resume_to_text(p: dict) -> str:
    """Flatten the structured resume back to plain text (for ATS, matching, export checks)."""
    out = [p.get("name", ""), p.get("email", ""), p.get("phone", ""), p.get("summary", "")]
    out += p.get("education", [])
    out.append(", ".join(p.get("skills", [])))
    for key in ("projects", "experience"):
        for it in p.get(key, []):
            out.append(it.get("title", ""))
            out += [f"- {b}" for b in it.get("bullets", [])]
    out += p.get("certifications", [])
    return "\n".join(x for x in out if x)


def restructure_with_llm(text: str, lang: str = "en") -> str | None:
    """Informal resume -> standard headings. Uses ONLY facts already in the text.
    The result is only a *proposal*; the user must approve it (see rewrite.py)."""
    system = ("Reorganize this resume text under the headings: Summary, Education, Skills, Projects, "
              "Experience, Certifications. Use ONLY information present in the text. Do NOT add skills, "
              "companies, dates or numbers. Omit empty sections. Use '- ' for bullets. Plain text only.")
    return llm.ask(system, text[:6000])
