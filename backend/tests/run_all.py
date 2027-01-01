"""Run every test file. Usage (from the project folder):  python backend/tests/run_all.py"""

import os

os.environ.setdefault("RATE_LIMIT", "off")
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
failed = []
# Windows consoles/pipes default to cp1252; force UTF-8 so test output never crashes
env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
for name in [
    "test_modules.py",
    "test_v5.py",
    "test_proctor.py",
    "test_content.py",
    "test_paper_features.py",
    "test_robustness.py",
    "test_api.py",
    "test_integration.py",
    "test_roles_auth.py",
    "test_resume_score.py",
    "test_features.py",
    "test_chaos.py",
    "test_phase1.py",
    "test_classroom.py",
    "test_tools3.py",
    "test_email.py",
]:
    print(f"\n=== {name} ===", flush=True)
    code = subprocess.call([sys.executable, os.path.join("tests", name)], cwd=ROOT, env=env)
    if code != 0:
        failed.append(name)
print("\n" + ("ALL TEST FILES PASSED" if not failed else "FAILED: " + ", ".join(failed)))
sys.exit(1 if failed else 0)
