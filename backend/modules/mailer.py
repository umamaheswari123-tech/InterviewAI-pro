"""Sends email through Brevo's HTTPS API (free Render services cannot use SMTP ports).
Off until BREVO_API_KEY and MAIL_FROM are both set."""

import json
import logging
import os
import urllib.request

URL = "https://api.brevo.com/v3/smtp/email"
log = logging.getLogger(__name__)


def enabled():
    return bool(os.getenv("BREVO_API_KEY", "").strip() and os.getenv("MAIL_FROM", "").strip())


def send(to, subject, text):
    """True if Brevo accepted the message. Never raises, never logs the key or the message."""
    if not enabled() or not to:
        return False
    body = {
        "sender": {"name": "InterviewAI Pro", "email": os.environ["MAIL_FROM"].strip()},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text,
    }
    request = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        method="POST",
        headers={"api-key": os.environ["BREVO_API_KEY"].strip(), "content-type": "application/json", "accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:  # nosec B310 - fixed https URL
            return 200 <= reply.status < 300
    except Exception as e:
        log.warning("Email not sent (%s %s)", type(e).__name__, getattr(e, "code", ""))
        return False
