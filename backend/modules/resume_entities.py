"""
Resume entity extraction (v5): education, organisations, locations, CGPA.
=========================================================================
Uses spaCy (en_core_web_sm) when it is installed, to detect organisations (colleges,
companies) and places. If spaCy or its model is missing, a regex fallback is used so the
app never breaks. Degrees and CGPA are always found with regex, because the small spaCy
model mislabels degree names such as "B.Tech".

Optional install:
    pip install spacy
    python -m spacy download en_core_web_sm
"""

import re

try:
    import spacy
    _NLP = spacy.load("en_core_web_sm", disable=["lemmatizer"])
    SPACY_AVAILABLE = True
except Exception:
    _NLP = None
    SPACY_AVAILABLE = False

_DEGREE_RE = re.compile(
    r"\b(B\.?\s?Tech|M\.?\s?Tech|B\.?\s?E\.?|M\.?\s?E\.?|B\.?\s?Sc|M\.?\s?Sc|BCA|MCA|MBA|"
    r"Ph\.?\s?D|Bachelor(?:'s)? of [A-Za-z ]{3,30}|Master(?:'s)? of [A-Za-z ]{3,30}|"
    r"Intermediate|Diploma|SSC|HSC)\b", re.IGNORECASE)
_CGPA_RE = re.compile(r"\b(?:CGPA|GPA)\s*[:\-]?\s*(\d{1,2}(?:\.\d{1,2})?)", re.IGNORECASE)
_PERCENT_RE = re.compile(r"\b(\d{2}(?:\.\d{1,2})?)\s*%")
_YEAR_RE = re.compile(r"\b(20[0-4]\d|19[89]\d)\b")
_ORG_FALLBACK_RE = re.compile(
    r"\b([A-Z][A-Za-z&.]+(?:\s+[A-Z][A-Za-z&.]+){0,5}\s+"
    r"(?:Institute|University|College|School|Technologies|Solutions|Systems|Labs|Pvt|Ltd|Inc))\b")


def _dedupe(seq, limit=8):
    seen, out = set(), []
    for x in seq:
        k = re.sub(r"\s+", " ", x).strip()
        if k and k.lower() not in seen:
            seen.add(k.lower())
            out.append(k)
    return out[:limit]


_BAD_ORG_SUFFIX = re.compile(r"\b(intern(ship)?|experience|education|skills?|projects?|summary|objective)\b", re.I)
_BAD_LOC = re.compile(r"\b(science|engineering|computer|technology|skills?|education|data|learning|intelligence)\b", re.I)


def _clean(items, bad_pattern=None):
    """Drop noise (short acronyms like SQL, section words) and entries contained in longer ones."""
    kept = []
    for x in items:
        x = re.sub(r"\s+", " ", x).strip(" ,.-|")
        if len(x) < 4 or (x.isupper() and len(x) < 6):
            continue
        if _DEGREE_RE.fullmatch(x):          # the spaCy model sometimes tags "B.Tech" as an organisation
            continue
        if bad_pattern and bad_pattern.search(x):
            continue
        kept.append(x)
    kept = _dedupe(kept, limit=20)
    return [x for x in kept if not any(x != y and x.lower() in y.lower() for y in kept)][:8]


def extract_profile(text):
    """Return {"degrees", "cgpa", "organizations", "locations", "years", "engine"}."""
    text = text or ""
    degrees = _dedupe(m.group(0) for m in _DEGREE_RE.finditer(text))
    cgpa = _CGPA_RE.search(text)
    years = sorted({int(y) for y in _YEAR_RE.findall(text)})

    orgs, locs, engine = [], [], "regex"
    if SPACY_AVAILABLE:
        engine = "spaCy"
        doc = _NLP(text[:100000])
        orgs = [e.text for e in doc.ents if e.label_ == "ORG"]
        locs = [e.text for e in doc.ents if e.label_ == "GPE"]
    orgs += [m.group(1) for m in _ORG_FALLBACK_RE.finditer(text)]

    return {
        "degrees": degrees,
        "cgpa": float(cgpa.group(1)) if cgpa else None,
        "organizations": _clean(orgs, _BAD_ORG_SUFFIX),
        "locations": _clean(locs, _BAD_LOC),
        "years": years,
        "engine": engine,
    }
