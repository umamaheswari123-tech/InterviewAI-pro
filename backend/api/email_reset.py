"""Forgot password by email: a short-lived, single-use code."""

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

from modules import auth, db, mailer, ratelimit

MINUTES, TRIES = 15, 5
SENT = "If that account has an email, a code has been sent to it. Check the spam folder too."
BAD = "That code is wrong or has expired."


class AskIn(BaseModel):
    identifier: str = Field(min_length=1, max_length=120)


class UseIn(AskIn):
    code: str = Field(min_length=4, max_length=20)
    new_password: str = Field(max_length=128)


def _send_code(identifier):
    """Runs after the reply is sent, so timing does not reveal whether the account exists."""
    row = db.find_user_for_login(identifier)
    if not row or not row["email"]:
        return
    if ratelimit.enabled() and not ratelimit.LIMITERS["mail"].allow(f"mail:{row['id']}"):
        return
    code = "".join(secrets.choice(auth._CODE_CHARS) for _ in range(8))
    expires = (datetime.now(timezone.utc) + timedelta(minutes=MINUTES)).isoformat()
    db.save_email_code(row["id"], auth.hash_password(code), expires)
    mailer.send(
        row["email"],
        "Your password reset code",
        f"Username: {row['username']}\nReset code: {code}\n\nIt works once, for {MINUTES} minutes. "
        "If you did not ask for it, ignore this email.",
    )


def register(app):

    @app.get("/api/auth/email-reset")
    def status():
        return {"enabled": mailer.enabled()}

    @app.post("/api/auth/email-reset/request")
    def ask(body: AskIn, tasks: BackgroundTasks):
        if not mailer.enabled():
            raise HTTPException(400, "Email is not set up on this server. Use your recovery code.")
        tasks.add_task(_send_code, body.identifier.strip())
        return {"message": SENT}

    @app.post("/api/auth/email-reset/confirm")
    def confirm(body: UseIn, tasks: BackgroundTasks):
        password = body.new_password
        if not (len(password) >= 8 and any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
            raise HTTPException(400, "New password must be at least 8 characters with letters and numbers.")
        row = db.find_user_for_login(body.identifier.strip())
        saved = db.use_email_code_try(row["id"], TRIES) if row else None
        if (
            not saved
            or saved["expires"] < datetime.now(timezone.utc).isoformat()
            or not auth.verify_password(body.code.strip().upper(), saved["code_hash"])
            or not db.delete_email_code(row["id"])
        ):  # only one request can use a code
            raise HTTPException(400, BAD)
        db.set_password_hash(row["id"], auth.hash_password(password))
        db.add_audit(row["username"], "account.password_reset_by_email", row["username"])
        tasks.add_task(
            mailer.send,
            row["email"],
            "Your password was changed",
            "Your InterviewAI Pro password was just reset. If this was not you, contact your admin.",
        )
        return {"ok": True}
