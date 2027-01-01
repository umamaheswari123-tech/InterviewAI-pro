"""Phase 1: audit log and paging. Uses a temporary database."""

import os

os.environ["REQUIRE_EMAIL"] = "off"  # this file registers test users without email
import sys
import tempfile

TMP = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(TMP, "p1.db").replace("\\", "/")
os.environ["JWT_SECRET"] = "test-secret-" + "x" * 30
os.environ["RATE_LIMIT"] = "off"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402
from modules import db  # noqa: E402

checks = 0


def ok(condition, label):
    global checks
    assert condition, label
    checks += 1


def register(c, name):
    r = c.post("/api/auth/register", json={"username": name, "password": "Goodpass123", "confirm": "Goodpass123"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, r.json()["user"]


def c_factory():
    return TestClient(app)


def done(name):
    print(f"All {checks} {name} checks passed.")


def main():
    with c_factory() as c:
        head, admin = register(c, "boss")
        db.set_user_role(admin["id"], "admin")
        student_head, student = register(c, "student1")
        for i in range(30):
            db.create_user(f"bulk{i}", "x", "")

        ok(isinstance(c.get("/api/admin/users", headers=head).json(), list), "no page parameter: full list as before")
        p1 = c.get("/api/admin/users?page=1", headers=head).json()
        ok((len(p1["items"]), p1["total"], p1["pages"]) == (25, 32, 2), "first page")
        ok(len(c.get("/api/admin/users?page=2", headers=head).json()["items"]) == 7, "second page")
        for bad in ("0", "-5", "999999999999999999999"):
            ok(c.get("/api/admin/users?page=" + bad, headers=head).status_code == 200, "out of range page " + bad)
        ok(c.get("/api/admin/users?page=abc", headers=head).status_code == 422, "non-number page")
        ok(c.get("/api/admin/audit", headers=student_head).status_code == 403, "students cannot read the audit log")

        q = {
            "role": "QA Tester",
            "question": "What is a test case?",
            "model_answer": "Inputs and expected results.",
            "type": "technical",
            "keywords": ["inputs"],
        }
        ok(c.post("/api/admin/questions", json=q, headers=head).status_code == 200, "add question")
        qp = c.get("/api/admin/questions?page=1", headers=head).json()
        ok(qp["items"][0]["keywords"] == ["inputs"], "paged questions keep keywords")
        sid = student["id"]
        c.put(f"/api/admin/users/{sid}/role", json={"role": "faculty"}, headers=head)
        c.put(f"/api/admin/users/{sid}/password", headers=head)
        c.delete(f"/api/admin/users/{sid}", headers=head)
        log = c.get("/api/admin/audit", headers=head).json()["items"]
        ok(
            [e["action"] for e in log] == ["user.delete", "user.password_reset", "user.role_change", "question.add"],
            "actions recorded, newest first",
        )
        ok(log[0]["target"] == "student1" and log[0]["actor"] == "boss", "who did what to whom")
        ok("Goodpass" not in str(log), "no passwords in the log")

        db.add_audit("x" * 500, "y" * 500, "z" * 500)
        ok(len(db.page_audit(1)["items"][0]["actor"]) == 40, "long values are cut")
        db.audit_log.drop(db.engine)
        ok(
            c.post("/api/admin/categories", json={"name": "Temp", "jd_text": "python"}, headers=head).status_code == 200,
            "a broken audit table does not break the action",
        )

    done("phase 1")


if __name__ == "__main__":
    main()
