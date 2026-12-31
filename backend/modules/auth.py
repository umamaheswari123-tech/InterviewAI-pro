"""
Authentication helpers (v5)
===========================
Passwords are never stored in plain text. Each password gets a random salt and is
hashed with PBKDF2-HMAC-SHA256 (200,000 iterations) from Python's standard library,
so no extra dependency is needed.
"""

import hashlib
import hmac
import os
import re

from modules import db

ITERATIONS = 200_000
USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _algo, iters, salt_hex, hash_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters)
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def validate_registration(username, password, confirm, email=""):
    """Return an error message, or None if everything is valid."""
    if not USERNAME_RE.match(username or ""):
        return "Username must be 3-30 characters: letters, numbers, dot, underscore or hyphen."
    if len(password or "") < 8:
        return "Password must be at least 8 characters."
    if len(password) > 128:
        return "Password must be at most 128 characters."
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        return "Password must contain at least one letter and one number."
    if password != confirm:
        return "Passwords do not match."
    if email and (len(email) > 120 or not EMAIL_RE.match(email)):
        return "Email address looks invalid or too long."
    return None


def email_required():
    """New accounts need an email unless REQUIRE_EMAIL=off."""
    return os.getenv("REQUIRE_EMAIL", "on").strip().lower() != "off"


def update_email(user, password, email):
    """Add or change the email of a logged-in user. Returns an error message, or None."""
    row = db.get_user(user["username"])
    if not row or not verify_password(password or "", row["password_hash"]):
        return "Current password is incorrect."
    email = (email or "").strip()
    if len(email) > 120 or not EMAIL_RE.match(email):
        return "Enter a valid email address."
    if email.lower() != (row["email"] or "").lower() and db.email_taken(email):
        return "That email is already used by another account."
    db.set_email(row["id"], email)
    return None


def register(username, password, confirm, email=""):
    """Returns (user_dict, None) on success or (None, error_message)."""
    err = validate_registration(username, password, confirm, email)
    if err:
        return None, err
    if email and db.email_taken(email):
        return None, "That email is already used by another account."
    user = db.create_user(username, hash_password(password), email)
    if user:
        user["recovery_code"] = issue_recovery_code(user["id"])   # shown once, right after registration
    if user is None:
        return None, "That username is already taken."
    return user, None


def login_with_status(username, password):
    """Log in with a username or an e-mail address. Returns (user_dict, None) on success or (None, error_message).
    Accounts lock for a few minutes after repeated failures (stored in the database, so a
    page refresh or a new browser session does not reset the counter)."""
    row = db.find_user_for_login(username or "")
    if not row:
        verify_password(password or "", "pbkdf2_sha256$1$00$00")  # keep timing similar
        return None, "Invalid username or password."
    minutes = db.get_lock_status(row["username"])
    if minutes:
        return None, f"Too many failed attempts. Try again in about {minutes} minute(s)."
    if not verify_password(password or "", row["password_hash"]):
        db.record_failed_login(row["username"])
        return None, "Invalid username or password."
    db.reset_failed_logins(row["username"])
    return {"id": row["id"], "username": row["username"],
            "email": row["email"], "role": row["role"]}, None


def login(username, password):
    """Returns the user dict (without password hash) or None."""
    return login_with_status(username, password)[0]


_CODE_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"          # no look-alike characters (0/O, 1/I/L)


def new_recovery_code():
    import secrets
    raw = "".join(secrets.choice(_CODE_CHARS) for _ in range(12))
    return "-".join(raw[i:i + 4] for i in range(0, 12, 4))


def issue_recovery_code(user_id):
    """Create a new one-time recovery code (shown once; only its hash is stored). Replaces the old one."""
    code = new_recovery_code()
    db.set_recovery_hash(user_id, hash_password(code))
    return code


def reset_password_with_code(username, code, new_password):
    """Forgot-password flow that needs no e-mail. Returns (new_recovery_code, None) or (None, error)."""
    generic = "Username or recovery code is not correct."
    from modules import ratelimit
    if ratelimit.enabled() and not ratelimit.LIMITERS["reset"].allow("reset:" + (username or "").strip().lower()):
        return None, "Too many attempts for this account. Please wait 15 minutes and try again."
    row = db.get_user(username or "")
    code = (code or "").strip().upper().replace(" ", "")
    if not row or not row.get("recovery_hash") or not verify_password(code, row["recovery_hash"]):
        return None, generic
    if not (8 <= len(new_password or "") <= 128) or not (any(c.isalpha() for c in new_password)
                                            and any(c.isdigit() for c in new_password)):
        return None, "New password must be at least 8 characters with letters and numbers."
    db.set_password_hash(row["id"], hash_password(new_password))
    return issue_recovery_code(row["id"]), None


def change_password(username, old_password, new_password):
    """Returns an error message, or None on success."""
    row = db.get_user(username)
    if not row or not verify_password(old_password or "", row["password_hash"]):
        return "Current password is incorrect."
    if not (8 <= len(new_password or "") <= 128) or not (any(c.isalpha() for c in new_password)
                                            and any(c.isdigit() for c in new_password)):
        return "New password must be at least 8 characters with letters and numbers."
    db.set_password_hash(row["id"], hash_password(new_password))
    return None
