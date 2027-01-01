"""OPTIONAL AI coach. Off unless the ANTHROPIC_API_KEY environment variable is set. Nothing is sent anywhere
until the user presses the button, and only the text they submit is sent. The app works fully without it.
The model is told not to invent facts about the user."""

import json
import os
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
MODEL = os.environ.get("AI_MODEL", "claude-sonnet-4-6")
SYSTEM = (
    "You are a strict but kind interview and resume coach for a fresher in India. Reply in simple English, "
    "under 150 words, as a short list. Never invent experience, numbers or projects the user did not write. "
    "If something is missing, tell the user what to add."
)


def available():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _ask(prompt, max_tokens=400):
    body = json.dumps(
        {"model": MODEL, "max_tokens": max_tokens, "system": SYSTEM, "messages": [{"role": "user", "content": prompt}]}
    ).encode()
    req = urllib.request.Request(
        API_URL,
        data=body,
        method="POST",
        headers={"content-type": "application/json", "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
    )
    with urllib.request.urlopen(req, timeout=25) as r:
        data = json.loads(r.read().decode())
    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()


def improve_answer(question, answer, role):
    if not available():
        raise RuntimeError("AI coach is not configured on this server.")
    return _ask(
        f"Role: {role}\nInterview question: {question[:500]}\nCandidate answer: {answer[:2000]}\n"
        "Give: 1) what is good, 2) what is missing, 3) one improved version of the first sentence."
    )


def improve_bullets(bullets):
    if not available():
        raise RuntimeError("AI coach is not configured on this server.")
    joined = "\n".join(f"- {b[:200]}" for b in bullets[:6])
    return _ask(
        "Rewrite each resume bullet to start with an action verb and leave a <number> placeholder where a "
        f"real metric is needed. Keep only facts that are in the bullet.\n{joined}"
    )
