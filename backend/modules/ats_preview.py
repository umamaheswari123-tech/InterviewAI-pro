"""'How a resume parser sees your resume': the text that was really extracted, which sections and contact
details were found, and warnings about things that commonly confuse parsers (two columns, icons, scanned
pages). Rule-based; it shows what THIS app's parser reads, which is only a hint about real employer systems."""

import re

from modules.resume_score import _EMAIL, _headings, _lines, has_phone


def ats_preview(text, skills=None, layout_gap_share=None):
    text = text or ""
    lines = _lines(text)
    low = text.lower()
    heads = sorted(_headings(lines))
    contact = {"email": bool(_EMAIL.search(text)), "phone": has_phone(text), "linkedin": "linkedin" in low, "github": "github" in low}
    warnings = []
    spaced = sum(1 for ln in lines if re.search(r"\S {4,}\S", ln) or "\t" in ln)
    if (layout_gap_share is not None and layout_gap_share > 0.3) or (lines and spaced / len(lines) > 0.25):
        warnings.append(
            "Many lines have big gaps inside them. This usually means a two-column layout or a table: "
            "parsers may read the columns mixed together. Use one column."
        )
    if text.count("\u2022") == 0 and sum(1 for ln in lines if re.match(r"^\s*[-*]\s+\S", ln)) == 0 and len(lines) > 15:
        warnings.append("No bullet points were detected. If your resume has bullets, the PDF may be hiding them.")
    if "\ufffd" in text or len(re.findall(r"[\ue000-\uf8ff]", text)) > 0:
        warnings.append("Some symbols could not be read (icons or special fonts). Replace icons with plain words.")
    if len(text.strip()) < 400 and lines:
        warnings.append("Very little text was extracted. A scanned or image-based PDF cannot be read: export a text PDF.")
    missing = [n for n in ("education", "skills", "projects") if n not in heads]
    if missing:
        warnings.append("Section headings not found: " + ", ".join(missing) + ". Use plain headings such as Education, Skills, Projects.")
    if not contact["email"] or not contact["phone"]:
        warnings.append("Email or phone was not detected near the top. Put contact details in the page body, not in a header or image.")
    return {
        "sections": heads,
        "contact": contact,
        "warnings": warnings,
        "characters": len(text),
        "lines": len(lines),
        "skills": list(skills or []),
        "excerpt": text.strip()[:2200],
    }
