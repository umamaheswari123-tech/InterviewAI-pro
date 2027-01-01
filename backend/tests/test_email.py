"""Reset by email, with the mail provider replaced."""

import json
import os
import re

from test_phase1 import c_factory, done, ok, register

from modules import db, mailer, ratelimit

os.environ["REQUIRE_EMAIL"] = "off"
os.environ.pop("BREVO_API_KEY", None)
box = []


class Reply:
    status = 201

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake(request, timeout):
    box.append(json.loads(request.data))
    return Reply()


mailer.urllib.request.urlopen = fake
ask, use = "/api/auth/email-reset/request", "/api/auth/email-reset/confirm"
with c_factory() as c:
    head, u = register(c, "mailme")
    db.set_email(u["id"], "me@example.com")
    ok(c.get("/api/auth/email-reset").json() == {"enabled": False}, "off without keys")
    ok(c.post(ask, json={"identifier": "mailme"}).status_code == 400 and not box, "nothing sent when off")
    os.environ.update(BREVO_API_KEY="test-key", MAIL_FROM="from@example.com")
    a = c.post(ask, json={"identifier": "nobody"}).json()
    b = c.post(ask, json={"identifier": "me@example.com"}).json()
    ok(a == b and len(box) == 1, "same reply, one email")
    code = re.search(r"Reset code: (\w+)", box[0]["textContent"]).group(1)
    body = {"identifier": "mailme", "code": code, "new_password": "Newpass123"}
    ok(c.post(use, json={**body, "code": "WRONG123"}).status_code == 400, "wrong code")
    ok(c.post(use, json={**body, "new_password": "short"}).status_code == 400, "weak password")
    ok(c.post(use, json=body).status_code == 200, "reset")
    ok(c.post(use, json=body).status_code == 400, "code works once")
    ok(c.get("/api/dashboard", headers=head).status_code == 401, "old session ended")
    ok(c.post("/api/auth/login", json={"username": "mailme", "password": "Newpass123"}).status_code == 200, "login")
    c.post(ask, json={"identifier": "mailme"})
    good = re.search(r"Reset code: (\w+)", box[-1]["textContent"]).group(1)
    for _ in range(5):
        c.post(use, json={**body, "code": "WRONG123"})
    ok(c.post(use, json={**body, "code": good}).status_code == 400, "locked after five wrong tries")

    def broken(request, timeout):
        raise OSError("down")

    mailer.urllib.request.urlopen = broken
    ok(c.post(ask, json={"identifier": "mailme"}).status_code == 200, "provider outage does not crash")

os.environ["RATE_LIMIT"] = "on"
mailer.urllib.request.urlopen = fake
with c_factory() as c:
    before = len(box)
    codes = [c.post(ask, json={"identifier": "mailme"}).status_code for _ in range(5)]
    ok(codes == [200] * 5 and len(box) - before == 3, "works with limits on; at most 3 emails an hour")
ok(all(ratelimit.bucket_for(p, "POST") in ratelimit.LIMITERS for p in (ask, use, "/api/auth/login", "/api/resume/x")), "every group exists")
os.environ["RATE_LIMIT"] = "off"

done("email reset")
