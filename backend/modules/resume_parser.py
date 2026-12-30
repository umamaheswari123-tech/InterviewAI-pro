"""
Resume parser: text extraction (PDF / DOCX / TXT) + taxonomy-based skill extraction.

Interface (exactly what app.py uses):
    load_skill_taxonomy()                 -> (all_skills: list[str], taxonomy: dict[category, list[str]])
    extract_text(file, filename)          -> str
    extract_skills(text, all_skills)      -> list[str]   (canonical lowercase skill names)
    categorize_skills(skills, taxonomy)   -> dict[category, list[str]]  (non-empty categories only)
"""

import io
import json
import os
import re
from functools import lru_cache

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAXONOMY_PATH = os.path.join(BASE_DIR, "data", "skill_taxonomy.json")

# Skills whose names are ordinary words / single letters. Matching them as plain
# words would create false positives ("go to market", "R&D", "grade C"), so they are
# only accepted in skill-list context ("Skills: Python, C, R") or with a qualifier.
AMBIGUOUS = {
    "c": [r"\bC\s+(?:programming|language)\b"],
    "r": [r"\bR\s+(?:programming|language)\b", r"\bggplot2?\b"],
    "go": [r"\bgolang\b", r"\bGo\s+(?:programming|language)\b"],
}
_LIST_CONTEXT = r"(?:^|[,;|/\u2022\u00b7:(\n\r\t])\s*{tok}\.?\s*(?=$|[,;|/\u2022\u00b7)\n\r\t])"
_AMBIGUOUS_LIST_TOKEN = {"c": "C", "r": "R", "go": "Go"}
CASE_SENSITIVE = {"excel": "Excel"}  # "excel in teamwork" is a verb; "Excel" in a skills list is the tool


@lru_cache(maxsize=1)
def _load_config():
    with open(TAXONOMY_PATH, "r", encoding="utf-8") as f:
        raw = json.load(f)
    categories = {c: [s.lower() for s in skills] for c, skills in raw["categories"].items()}
    aliases = {a.lower(): s.lower() for a, s in raw.get("aliases", {}).items()}
    return categories, aliases


def load_skill_taxonomy():
    """Return (all_skills, taxonomy). all_skills is longest-first so multi-word skills win."""
    categories, _ = _load_config()
    all_skills = sorted({s for skills in categories.values() for s in skills}, key=lambda s: (-len(s), s))
    return all_skills, {c: list(v) for c, v in categories.items()}


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------
def _read_bytes(file):
    if isinstance(file, (bytes, bytearray)):
        return bytes(file)
    if hasattr(file, "getvalue"):
        return file.getvalue()
    if hasattr(file, "seek"):
        try:
            file.seek(0)
        except Exception:
            pass
    if hasattr(file, "read"):
        data = file.read()
        return data.encode("utf-8") if isinstance(data, str) else data
    raise ValueError("Unsupported file object")


# Limits that keep the app fast and the memory small, even for a huge or hostile upload
MAX_FILE_BYTES = 6 * 1024 * 1024
MAX_PDF_PAGES = 15
MAX_TEXT_CHARS = 60000


def _pdf_text(data):
    import pdfplumber
    parts = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages[:MAX_PDF_PAGES]:
            parts.append(page.extract_text() or "")
    return clean_pdf_text("\n".join(parts))


def pdf_layout_hint(data):
    """Share (0-1) of text lines whose words are separated by a wide horizontal gap. A high share means columns or a
    table, which many parsers read mixed together. Returns None if it cannot be measured."""
    try:
        import pdfplumber
        wide = total = 0
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages[:MAX_PDF_PAGES]:
                rows = {}
                for w in page.extract_words():
                    rows.setdefault(round(w["top"] / 3), []).append(w)
                for ws in rows.values():
                    ws.sort(key=lambda w: w["x0"])
                    if len(ws) < 3:
                        continue
                    total += 1
                    if any(b["x0"] - a["x1"] > 28 for a, b in zip(ws, ws[1:])):
                        wide += 1
        return round(wide / total, 2) if total >= 6 else None
    except Exception:
        return None


def clean_pdf_text(text):
    """PDFs made by Word, Canva or Google Docs often give bullets as '(cid:127)' and private-use symbols
    (icons next to phone / email). Turn bullets into a real bullet character and drop the icon noise."""
    text = re.sub(r"\(cid:\d+\)", "\u2022", text or "")
    text = re.sub(r"[\ue000-\uf8ff\uf000-\uf0ff]", " ", text)           # private-use icon glyphs
    return text


MAX_DOCX_UNPACKED = 40 * 1024 * 1024


def _check_docx_size(data):
    """A DOCX is a zip file: refuse one that would unpack to something huge (a 'zip bomb')."""
    import zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_DOCX_UNPACKED or len(z.infolist()) > 2000:
                raise ValueError("This DOCX file is too large when unpacked. Export it again as a normal PDF or DOCX.")
    except zipfile.BadZipFile:
        raise ValueError("This DOCX file is damaged. Export it again as a PDF or DOCX.")


def _docx_text(data):
    _check_docx_size(data)
    import docx
    document = docx.Document(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def _txt_text(data):
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def normalize_text(text):
    """Make the text safe and fast to analyse: no control characters, one space between words, no endless runs of
    the same character ('--------'), no endless lines, and a hard size limit (a real resume is about 5,000 characters)."""
    text = (text or "").replace("\x00", " ")[:MAX_TEXT_CHARS]
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"([^\w\s])\1{9,}", r"\1" * 9, text)        # long runs of one symbol
    text = re.sub(r"(\d)\1{14,}", r"\1" * 14, text)            # long runs of one digit
    return "\n".join(ln[:1500] for ln in text.split("\n")).strip()


def extract_text(file, filename):
    """Extract plain text from a PDF, DOCX or TXT upload."""
    ext = os.path.splitext(filename or "")[1].lower()
    data = _read_bytes(file)
    if not data:
        raise ValueError("The file is empty. Please upload your resume again.")
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("The file is larger than 6 MB. Please upload a smaller resume.")
    if ext not in (".pdf", ".docx", ".txt"):
        raise ValueError(f"Unsupported file type '{ext}'. Please upload a PDF, DOCX or TXT file.")
    try:
        if ext == ".pdf":
            text = _pdf_text(data)
        elif ext == ".docx":
            text = _docx_text(data)
        else:
            text = _txt_text(data)
    except Exception:
        # corrupt, password protected or not really a PDF/DOCX
        raise ValueError("This file could not be read. It may be corrupt or password protected. "
                         "Please export your resume again as a normal PDF or DOCX.")
    return normalize_text(text)


# ---------------------------------------------------------------------------
# Skill extraction
# ---------------------------------------------------------------------------
def _flex(term):
    """Regex for a skill that tolerates hyphen/space/no-separator variants."""
    parts = [re.escape(p) for p in re.split(r"[\s\-]+", term) if p]
    return r"[\s\-]*".join(parts)


@lru_cache(maxsize=8)
def _compile(all_skills_key):
    _, aliases = _load_config()
    skills = list(all_skills_key)
    skill_set = set(skills)
    table = {}  # canonical -> list of compiled patterns
    left, right = r"(?<![A-Za-z0-9+#])", r"(?![A-Za-z0-9+#])"
    for skill in skills:
        pats = []
        if skill in AMBIGUOUS:
            pats += [re.compile(p) for p in AMBIGUOUS[skill]]
            tok = _AMBIGUOUS_LIST_TOKEN.get(skill)
            if tok:
                pats.append(re.compile(_LIST_CONTEXT.format(tok=re.escape(tok)), re.M))
        elif skill in CASE_SENSITIVE:
            # capitalised tool name, and not used as a verb ("Excel in teamwork", "excel at ...")
            pats.append(re.compile(left + re.escape(CASE_SENSITIVE[skill]) + right
                                   + r"(?!\s+(?:in|at|as|with|to|your|their|the|a|an)\b)"))
        else:
            pats.append(re.compile(left + _flex(skill) + right, re.I))
        table[skill] = pats
    for alias, canonical in aliases.items():
        if canonical in skill_set and alias != canonical and alias not in skill_set:
            table[canonical].append(re.compile(left + _flex(alias) + right, re.I))
        elif canonical in skill_set and alias != canonical and alias in skill_set:
            pass  # alias is itself a skill; handled on its own
    return table


def extract_skills(text, all_skills):
    """Return the canonical skills from `all_skills` that appear in `text` (word-boundary match)."""
    if not text or not all_skills:
        return []
    text = re.sub(r"\s{2,}", " ", text[:MAX_TEXT_CHARS])      # long runs of blanks make the skill patterns crawl
    table = _compile(tuple(all_skills))
    found = []
    for skill, pats in table.items():
        if any(p.search(text) for p in pats):
            found.append(skill)
    return sorted(found)


def categorize_skills(skills, taxonomy):
    """Group skills by taxonomy category; unknown skills go under 'Other'."""
    grouped, placed = {}, set()
    for category, members in taxonomy.items():
        hit = [s for s in skills if s in members]
        if hit:
            grouped[category] = sorted(hit)
            placed.update(hit)
    other = sorted(s for s in skills if s not in placed)
    if other:
        grouped["Other"] = other
    return grouped
