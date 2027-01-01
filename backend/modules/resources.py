"""
Learning resources & practice topics (v5)
=========================================
Maps skills / missed interview concepts to curated study links
(data/learning_resources.json). If no curated link exists, a search link is generated
so every topic still gets a next step.
"""

import json
import os
import re
from collections import Counter
from urllib.parse import quote_plus

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESOURCES_PATH = os.path.join(BASE_DIR, "data", "learning_resources.json")

try:
    with open(RESOURCES_PATH, "r", encoding="utf-8") as f:
        _RES = {k.lower(): v for k, v in json.load(f).items()}
except Exception:
    _RES = {}


def _contains(key, text):
    return re.search(r"(?<![a-z0-9+#])" + re.escape(key) + r"(?![a-z0-9+#])", text) is not None


def get_resources(term, limit=2):
    """Return a list of {"title", "url"} for a skill/concept."""
    t = (term or "").lower().strip()
    if not t:
        return []
    if t in _RES:
        return _RES[t][:limit]
    for key, items in _RES.items():
        if _contains(key, t):
            return items[:limit]
    return [
        {
            "title": f"Search: {term} tutorial",
            "url": "https://www.google.com/search?q=" + quote_plus(f"{term} tutorial interview questions"),
        }
    ]


def practice_topics(evaluations, missing_skills=None, limit=6):
    """Most frequently missed concepts in this session, then missing resume skills."""
    counter = Counter()
    for ev in evaluations or []:
        for kw in ev.get("missed_keywords", []) or []:
            counter[str(kw).lower()] += 1
    topics = [k for k, _ in counter.most_common(limit)]
    for s in missing_skills or []:
        s = s.lower()
        if s not in topics and len(topics) < limit:
            topics.append(s)
    return topics[:limit]


def aggregate_missed(sessions, limit=8):
    """Concepts missed across ALL of a user's sessions -> [(concept, times_missed)]."""
    counter = Counter()
    for s in sessions or []:
        for ev in s.get("evaluations", []):
            for kw in ev.get("missed_keywords", []) or []:
                counter[str(kw).lower()] += 1
    return counter.most_common(limit)
