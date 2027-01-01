"""Rule-based bullet-point coach: finds weak lines in a resume and shows how to rewrite them.
It never invents facts: examples keep the user's own words and only show the pattern to follow."""

import re

from modules.resume_score import ACTION_VERBS, WEAK_PHRASES, _LEAD, _NOT_ACHIEVEMENT, _METRIC, _YEAR

_HEADING = re.compile(r"^[A-Z &/]{3,30}$")
_VERB_HINTS = [
    (r"\\bdeploy|\\bhost", "Deployed"),
    (r"\\btest", "Tested"),
    (r"\\btrain|\\bmodel|\\bclassif|\\bpredict", "Trained"),
    (r"\\banaly|\\binsight|\\breport", "Analyzed"),
    (r"\\bautomat|\\bscript", "Automated"),
    (r"\\bapi\\b|\\bwebsite|\\bweb app|\\bapp\\b|\\bapplication|\\bsite\\b|\\bsystem", "Built"),
]


def _verb_for(text):
    low = text.lower()
    for pat, verb in _VERB_HINTS:
        if re.search(pat.replace("\\\\", "\\"), low):
            return verb
    return "Developed"


def bullet_tips(text, limit=6):
    out = []
    for raw in (text or "").splitlines():
        line = _LEAD.sub("", raw.strip())
        words = line.split()
        if len(words) < 4 or _HEADING.match(line) or _NOT_ACHIEVEMENT.search(line) or "|" in line:
            continue
        low = line.lower()
        issues = []
        first = words[0].lower().strip(".,:;")
        weak = any(re.search(p, low) for p in WEAK_PHRASES)
        if weak:
            issues.append("Starts with a weak phrase: say what you actually did.")
        elif first not in ACTION_VERBS and len(words) >= 6:
            issues.append("Does not start with an action verb.")
        if not _METRIC.findall(_YEAR.sub(" ", line)) and len(words) >= 6:
            issues.append("No number: add accuracy, users, records, time saved or % improvement.")
        if len(words) > 28:
            issues.append("Too long: keep it under about 20 words.")
        if not issues or (len(issues) == 1 and "No number" in issues[0] and first in ACTION_VERBS and len(out) >= limit):
            continue
        core = re.sub(
            r"^(?:responsible for|worked on|helped (?:with|in)|duties (?:included|include)|tasked with)\\s+", "", line, flags=re.I
        )
        core = core[0].lower() + core[1:] if core else core
        example = core if core.split()[0].lower() in {v.lower() for v in ACTION_VERBS} and not weak else f"{_verb_for(core)} {core}"
        example = example.rstrip(".") + ", resulting in <add a real number: % / users / time saved>."
        out.append({"line": line[:160], "issues": issues, "example": example[:220]})
        if len(out) >= limit:
            break
    return out
