"""Job role catalog seeding/upgrade and login by username or email.
Run from the project root:   python backend/tests/test_roles_auth.py"""

import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
PASSED = 0


def check(cond, msg):
    global PASSED
    assert cond, "FAILED: " + msg
    PASSED += 1


def fresh_modules(db_file):
    """Import db/auth against a specific SQLite file (modules read DATABASE_URL at import time)."""
    os.environ["DATABASE_URL"] = "sqlite:///" + db_file
    import modules

    for m in ("db", "auth"):
        sys.modules.pop("modules." + m, None)
        if hasattr(modules, m):
            delattr(modules, m)
    from modules import auth, db

    db.init_db()
    return db, auth


# ---------------------------------------------------------------- new database gets every role
d = tempfile.mkdtemp()
db, auth = fresh_modules(os.path.join(d, "new.db"))
cats = db.list_categories()
check(len(cats) >= 30, f"new database seeded with {len(cats)} roles (30+ required)")
check(
    all(c["domain"] != "Other" for c in cats) and sum(1 for c in cats if c["interview_role"]) >= 0.6 * len(cats),
    "every bundled role has a domain; most can start an interview",
)
check(
    {c["domain"] for c in cats} >= {"Software Development", "Data & Analytics", "Cloud & DevOps", "Cyber Security", "Testing & QA"},
    "domains present",
)
n = len(cats)
db.init_db()
check(len(db.list_categories()) == n, "restarting does not duplicate roles")

# an admin deletes one role: it must not come back
victim = [c for c in cats if c["name"] == "PHP Developer"][0]
db.delete_category(victim["id"])
db2, _ = fresh_modules(os.path.join(d, "new.db"))
check(all(c["name"] != "PHP Developer" for c in db2.list_categories()), "a role deleted by the admin is not re-added")
# an admin adds a custom role: it is listed under Other and kept
check(db2.add_category("Quantum Chef", "We need a chef with quantum skills."), "admin can add a role")
q = [c for c in db2.list_categories() if c["name"] == "Quantum Chef"][0]
check(q["domain"] == "Other" and q["interview_role"] == "", "custom role goes to 'Other' without an interview role")

# ---------------------------------------------------------------- old database with only the 3 original roles is upgraded
old = os.path.join(d, "old.db")
db3, _ = fresh_modules(old)
con = sqlite3.connect(old)
con.execute("DELETE FROM job_categories")
for name, jd in db3._SEED_CATEGORIES:
    con.execute("INSERT INTO job_categories (name, jd_text) VALUES (?, ?)", (name, jd))
con.commit()
con.close()
db4, _ = fresh_modules(old)
names = {c["name"] for c in db4.list_categories()}
check(
    len(names) >= 30 and {"Python Developer", "Data Analyst", "ML Engineer"} <= names, "old 3-role database is upgraded to the full catalog"
)
check(len(names) == len(db4.list_categories()), "no duplicate role names after the upgrade")
orig = [c for c in db4.list_categories() if c["name"] == "ML Engineer"][0]
check("scikit-learn" in orig["jd_text"] and orig["domain"] == "AI & Machine Learning", "original role keeps its text and gets its domain")

# an old database that an admin already edited is left alone
edited = os.path.join(d, "edited.db")
db5, _ = fresh_modules(edited)
con = sqlite3.connect(edited)
con.execute("DELETE FROM job_categories")
con.execute("INSERT INTO job_categories (name, jd_text) VALUES ('Python Developer', 'my own edited text')")
con.commit()
con.close()
db6, _ = fresh_modules(edited)
check([c["name"] for c in db6.list_categories()] == ["Python Developer"], "an edited database is never touched")

# ---------------------------------------------------------------- login by username or email
db7, auth7 = fresh_modules(os.path.join(d, "auth.db"))
u1, e1 = auth7.register("anita", "Goodpass1", "Goodpass1", "")
check(e1 is None and u1["email"] == "", "registration works with NO email")
u2, e2 = auth7.register("ravi", "Goodpass1", "Goodpass1", "Ravi@Example.com")
check(e2 is None, "registration works with an email")
u3, e3 = auth7.register("ravi2", "Goodpass1", "Goodpass1", "ravi@example.com")
check(u3 is None and "already used" in e3, "the same email (any letter case) cannot be used twice")
check(auth7.register("bad", "Goodpass1", "Goodpass1", "not-an-email")[1] is not None, "invalid email is rejected")
ok, err = auth7.login_with_status("ravi", "Goodpass1")
check(ok and ok["username"] == "ravi", "login with username")
ok, err = auth7.login_with_status("RAVI@example.com", "Goodpass1")
check(ok and ok["username"] == "ravi", "login with email (case-insensitive)")
ok, err = auth7.login_with_status("ravi@example.com", "wrong")
check(ok is None and "Invalid" in err, "wrong password with email is refused")
ok, err = auth7.login_with_status("nobody@example.com", "Goodpass1")
check(ok is None and "Invalid" in err, "unknown email is refused with the same generic message")
ok, err = auth7.login_with_status("anita", "Goodpass1")
check(ok and ok["email"] == "", "a user without an email logs in with the username")
# two old accounts sharing one e-mail: email login must not guess
import sqlalchemy as sa

with db7.engine.begin() as conn:
    conn.execute(sa.update(db7.users).where(db7.users.c.username == "anita").values(email="ravi@example.com"))
check(db7.find_user_for_login("ravi@example.com") is None, "an e-mail shared by two accounts never logs anyone in")
check(db7.find_user_for_login("ravi")["username"] == "ravi", "username login still works then")

print(f"All {PASSED} role/auth checks passed.")
