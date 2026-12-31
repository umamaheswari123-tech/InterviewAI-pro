"""Small in-memory sliding-window rate limiter (per client address). Enough to slow down password guessing
and abuse on one server; for several servers use a shared store such as Redis. RATE_LIMIT=off disables it."""
import os
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, max_events, window_s):
        self.max, self.window = max_events, window_s
        self.hits = defaultdict(deque)

    def allow(self, key, now=None):
        now = time.monotonic() if now is None else now
        q = self.hits[key]
        while q and q[0] <= now - self.window:
            q.popleft()
        if len(q) >= self.max:
            return False
        q.append(now)
        if len(self.hits) > 5000:                      # forget idle clients
            for k in [k for k, v in self.hits.items() if not v or v[-1] <= now - self.window]:
                self.hits.pop(k, None)
        return True


def enabled():
    return os.environ.get("RATE_LIMIT", "on").lower() != "off"


# "auth" is per client address and generous because a whole college can share one address; password guessing is
# stopped per ACCOUNT instead ("user": login attempts, "reset": recovery-code attempts).
LIMITERS = {"auth": RateLimiter(120, 60), "frame": RateLimiter(120, 60), "default": RateLimiter(900, 60),
            "user": RateLimiter(10, 60), "reset": RateLimiter(8, 900),
            "heavy": RateLimiter(120, 60),     # builds documents or reads files: costly on a small server
            "mail": RateLimiter(3, 3600)}      # reset emails per account


def client_address(headers, peer):
    """The address to rate-limit on. X-Forwarded-For is trusted only when TRUST_PROXY=1 (set it when the app runs
    behind a proxy such as Render), because anyone can send that header themselves."""
    if os.environ.get("TRUST_PROXY", "").lower() in ("1", "true", "yes"):
        fwd = headers.get("x-forwarded-for", "").split(",")[0].strip()
        if fwd:
            return fwd
    return peer or "unknown"


def bucket_for(path, method):
    if path.startswith("/api/auth/email-reset/"):
        return "auth"                       # password guessing limit
    if path.startswith("/api/auth/") and method == "POST":
        return "auth"
    if path.startswith("/api/proctor/frame"):
        return "frame"
    if path.startswith(("/api/resume", "/api/report")) or path.endswith(".pdf"):
        return "heavy"
    return "default" if path.startswith("/api/") else None
