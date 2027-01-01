"""
Coding assessment (v5)
======================
Python coding problems graded against test cases.

SECURITY NOTE (read before deploying publicly)
----------------------------------------------
Submitted code is executed in a separate Python process with a timeout, an import/builtin
screen, and (on Linux/macOS) CPU-time and memory limits. This is fine for a local demo or a
trusted classroom. It is NOT a hardened sandbox: do not expose code execution to anonymous
strangers on the public internet. Set the environment variable  CODE_EXEC=off  (or put
CODE_EXEC = "off" in .streamlit/secrets.toml) on a public deployment to disable it.
"""

import ast
import json
import os
import subprocess
import sys
import tempfile

TIMEOUT_SECONDS = 5

FORBIDDEN_IMPORTS = {
    "os",
    "sys",
    "subprocess",
    "socket",
    "shutil",
    "pathlib",
    "ctypes",
    "importlib",
    "multiprocessing",
    "threading",
    "requests",
    "urllib",
    "http",
    "ftplib",
    "smtplib",
    "pickle",
    "marshal",
    "builtins",
    "signal",
    "resource",
    "glob",
    "tempfile",
}
FORBIDDEN_CALLS = {
    "eval",
    "exec",
    "compile",
    "open",
    "__import__",
    "input",
    "breakpoint",
    "globals",
    "locals",
    "vars",
    "getattr",
    "setattr",
    "delattr",
}

PROBLEMS = [
    {
        "id": "C01",
        "title": "Reverse a string",
        "difficulty": "easy",
        "function": "reverse_string",
        "statement": "Write `reverse_string(s)` that returns the string `s` reversed.",
        "starter": "def reverse_string(s):\n    # your code here\n    pass\n",
        "tests": [[["hello"], "olleh"], [[""], ""], [["a"], "a"], [["Python 3"], "3 nohtyP"]],
    },
    {
        "id": "C02",
        "title": "Palindrome check",
        "difficulty": "easy",
        "function": "is_palindrome",
        "statement": "Write `is_palindrome(s)` that returns True if `s` reads the same forwards and backwards, ignoring case and non-alphanumeric characters.",
        "starter": "def is_palindrome(s):\n    # your code here\n    pass\n",
        "tests": [[["Madam"], True], [["A man, a plan, a canal: Panama"], True], [["hello"], False], [[""], True]],
    },
    {
        "id": "C03",
        "title": "Factorial",
        "difficulty": "easy",
        "function": "factorial",
        "statement": "Write `factorial(n)` that returns n! for n >= 0 (factorial of 0 is 1).",
        "starter": "def factorial(n):\n    # your code here\n    pass\n",
        "tests": [[[0], 1], [[1], 1], [[5], 120], [[10], 3628800]],
    },
    {
        "id": "C04",
        "title": "Prime number check",
        "difficulty": "easy",
        "function": "is_prime",
        "statement": "Write `is_prime(n)` that returns True if n is a prime number, else False. (0 and 1 are not prime.)",
        "starter": "def is_prime(n):\n    # your code here\n    pass\n",
        "tests": [[[2], True], [[1], False], [[0], False], [[17], True], [[18], False], [[97], True]],
    },
    {
        "id": "C05",
        "title": "Count vowels",
        "difficulty": "easy",
        "function": "count_vowels",
        "statement": "Write `count_vowels(s)` that returns the number of vowels (a, e, i, o, u, case-insensitive) in `s`.",
        "starter": "def count_vowels(s):\n    # your code here\n    pass\n",
        "tests": [[["hello"], 2], [["AEIOU"], 5], [["xyz"], 0], [[""], 0]],
    },
    {
        "id": "C06",
        "title": "Remove duplicates (keep order)",
        "difficulty": "medium",
        "function": "remove_duplicates",
        "statement": "Write `remove_duplicates(items)` that returns a new list with duplicates removed, keeping the first occurrence order.",
        "starter": "def remove_duplicates(items):\n    # your code here\n    pass\n",
        "tests": [[[[1, 2, 2, 3, 1]], [1, 2, 3]], [[[]], []], [[["a", "b", "a"]], ["a", "b"]], [[[5, 5, 5]], [5]]],
    },
    {
        "id": "C07",
        "title": "Two sum",
        "difficulty": "medium",
        "function": "two_sum",
        "sort_result": True,
        "statement": "Write `two_sum(nums, target)` that returns the indices [i, j] (i != j) of the two numbers that add up to `target`. Exactly one solution exists. Order of the two indices does not matter.",
        "starter": "def two_sum(nums, target):\n    # your code here\n    pass\n",
        "tests": [[[[2, 7, 11, 15], 9], [0, 1]], [[[3, 2, 4], 6], [1, 2]], [[[3, 3], 6], [0, 1]]],
    },
    {
        "id": "C08",
        "title": "Valid parentheses",
        "difficulty": "medium",
        "function": "valid_parentheses",
        "statement": "Write `valid_parentheses(s)` that returns True if the brackets ()[]{} in `s` are balanced and correctly nested, else False.",
        "starter": "def valid_parentheses(s):\n    # your code here\n    pass\n",
        "tests": [[["()[]{}"], True], [["(]"], False], [["([{}])"], True], [["((("], False], [[""], True]],
    },
    {
        "id": "C09",
        "title": "Fibonacci number",
        "difficulty": "easy",
        "function": "fibonacci",
        "statement": "Write `fibonacci(n)` that returns the n-th Fibonacci number, where fibonacci(0) = 0 and fibonacci(1) = 1.",
        "starter": "def fibonacci(n):\n    # your code here\n    pass\n",
        "tests": [[[0], 0], [[1], 1], [[2], 1], [[10], 55], [[20], 6765]],
    },
    {
        "id": "C10",
        "title": "Anagram check",
        "difficulty": "easy",
        "function": "is_anagram",
        "statement": "Write `is_anagram(a, b)` that returns True if the two strings contain the same letters in any order, ignoring case and spaces.",
        "starter": "def is_anagram(a, b):\n    # your code here\n    pass\n",
        "tests": [[["listen", "silent"], True], [["Dormitory", "dirty room"], True], [["hello", "world"], False], [["", ""], True]],
    },
    {
        "id": "C11",
        "title": "Maximum subarray sum",
        "difficulty": "medium",
        "function": "max_subarray",
        "statement": "Write `max_subarray(nums)` that returns the largest sum of any contiguous (non-empty) part of the list `nums`.",
        "starter": "def max_subarray(nums):\n    # your code here\n    pass\n",
        "tests": [[[[-2, 1, -3, 4, -1, 2, 1, -5, 4]], 6], [[[1]], 1], [[[-3, -1, -2]], -1], [[[5, 4, -1, 7, 8]], 23]],
    },
    {
        "id": "C12",
        "title": "Merge two sorted lists",
        "difficulty": "medium",
        "function": "merge_sorted",
        "statement": "Write `merge_sorted(a, b)` that merges two sorted lists into one new sorted list.",
        "starter": "def merge_sorted(a, b):\n    # your code here\n    pass\n",
        "tests": [
            [[[1, 3, 5], [2, 4, 6]], [1, 2, 3, 4, 5, 6]],
            [[[], [1, 2]], [1, 2]],
            [[[1, 1], [1]], [1, 1, 1]],
            [[[5, 6], [1, 2]], [1, 2, 5, 6]],
        ],
    },
    {
        "id": "C13",
        "title": "Word frequency",
        "difficulty": "medium",
        "function": "word_frequency",
        "statement": "Write `word_frequency(text)` that returns a dictionary with the count of each word. Ignore case and ignore the punctuation characters . , ! ? ; :",
        "starter": "def word_frequency(text):\n    # your code here\n    pass\n",
        "tests": [
            [["the cat and the hat"], {"the": 2, "cat": 1, "and": 1, "hat": 1}],
            [["Hello, hello!"], {"hello": 2}],
            [[""], {}],
            [["a b a"], {"a": 2, "b": 1}],
        ],
    },
    {
        "id": "C14",
        "title": "Binary search",
        "difficulty": "medium",
        "function": "binary_search",
        "statement": "Write `binary_search(arr, target)` for a sorted list of distinct integers. Return the index of `target`, or -1 if it is not present.",
        "starter": "def binary_search(arr, target):\n    # your code here\n    pass\n",
        "tests": [[[[1, 3, 5, 7, 9], 7], 3], [[[1, 3, 5, 7, 9], 4], -1], [[[], 1], -1], [[[2], 2], 0], [[[1, 2, 3, 4, 5, 6], 1], 0]],
    },
    {
        "id": "C15",
        "title": "FizzBuzz",
        "difficulty": "easy",
        "function": "fizzbuzz",
        "statement": "Write `fizzbuzz(n)` that returns a list of strings for the numbers 1 to n: 'Fizz' for multiples of 3, 'Buzz' for multiples of 5, 'FizzBuzz' for multiples of both, otherwise the number as a string.",
        "starter": "def fizzbuzz(n):\n    # your code here\n    pass\n",
        "tests": [
            [[5], ["1", "2", "Fizz", "4", "Buzz"]],
            [[15], ["1", "2", "Fizz", "4", "Buzz", "Fizz", "7", "8", "Fizz", "Buzz", "11", "Fizz", "13", "14", "FizzBuzz"]],
            [[0], []],
            [[1], ["1"]],
        ],
    },
    {
        "id": "C16",
        "title": "Longest common prefix",
        "difficulty": "medium",
        "function": "longest_common_prefix",
        "statement": "Write `longest_common_prefix(strs)` that returns the longest string that is a prefix of every string in the list (empty string if there is none).",
        "starter": "def longest_common_prefix(strs):\n    # your code here\n    pass\n",
        "tests": [
            [[["flower", "flow", "flight"]], "fl"],
            [[["dog", "racecar", "car"]], ""],
            [[["same", "same"]], "same"],
            [[[]], ""],
            [[["a"]], "a"],
        ],
    },
]


def execution_enabled():
    val = os.environ.get("CODE_EXEC", "").strip().lower()
    if not val:
        try:
            import streamlit as st

            val = str(st.secrets.get("CODE_EXEC", "")).strip().lower()
        except Exception:
            val = ""
    return val != "off"


def get_problems():
    return PROBLEMS


def get_problem(problem_id):
    return next((p for p in PROBLEMS if p["id"] == problem_id), None)


def screen_code(code):
    """Return an error message if the code uses a forbidden import/call, else None."""
    if len(code) > 5000:
        return "Code is too long (max 5000 characters)."
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return f"Syntax error on line {e.lineno}: {e.msg}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] in FORBIDDEN_IMPORTS:
                    return f"Import of '{a.name}' is not allowed in the coding round."
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] in FORBIDDEN_IMPORTS:
                return f"Import from '{node.module}' is not allowed in the coding round."
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_CALLS:
                return f"Calling '{node.func.id}()' is not allowed in the coding round."
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return "Accessing dunder attributes is not allowed in the coding round."
    return None


_HARNESS = """
import json as _json
_tests = _json.loads({tests_json!r})
_results = []
for _args, _expected in _tests:
    try:
        _got = {func}(*_args)
        if {sort_result} and isinstance(_got, (list, tuple)):
            _got = sorted(_got)
        _ok = (_got == _expected)
        _results.append({{"ok": bool(_ok), "args": _args, "expected": _expected, "got": repr(_got)}})
    except Exception as _e:
        _results.append({{"ok": False, "args": _args, "expected": _expected, "got": "Error: " + type(_e).__name__ + ": " + str(_e)}})
print("@@RESULTS@@" + _json.dumps(_results, default=str))
"""


def _limit_resources():  # POSIX only
    try:
        import resource

        # a little above the wall-clock limit, so the timeout in run_submission always fires first
        resource.setrlimit(resource.RLIMIT_CPU, (TIMEOUT_SECONDS + 2, TIMEOUT_SECONDS + 2))
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
    except Exception:
        pass


def harness(problem):
    """The test runner appended to a solution (used on the server and in the browser)."""
    return _HARNESS.format(tests_json=json.dumps(problem["tests"]), func=problem["function"], sort_result=bool(problem.get("sort_result")))


def run_submission(problem, code):
    """Run user code against the problem's tests.
    Returns {"ok": bool, "error": str|None, "passed": int, "total": int, "percent": float, "cases": [...]}"""
    total = len(problem["tests"])
    fail = lambda msg: {"ok": False, "error": msg, "passed": 0, "total": total, "percent": 0.0, "cases": []}

    if not execution_enabled():
        return fail("Code execution is disabled on this deployment (CODE_EXEC=off).")
    err = screen_code(code)
    if err:
        return fail(err)

    script = code + "\n" + harness(problem)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "submission.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(script)
        kwargs = {}
        if os.name == "posix":
            kwargs["preexec_fn"] = _limit_resources
        try:
            proc = subprocess.run(
                [sys.executable, "-I", path],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",  # Windows would otherwise use cp1252 here
                timeout=TIMEOUT_SECONDS,
                cwd=tmp,
                **kwargs,
            )
        except subprocess.TimeoutExpired:
            return fail(f"Time limit exceeded ({TIMEOUT_SECONDS}s). Check for an infinite loop or very slow logic.")

    out = proc.stdout or ""
    if proc.returncode == -24:  # SIGXCPU: the process used up its CPU time on a very busy machine
        return fail(f"Time limit exceeded ({TIMEOUT_SECONDS}s). Check for an infinite loop or very slow logic.")
    if "@@RESULTS@@" not in out:
        msg = (proc.stderr or "Your code did not finish running.").strip().splitlines()
        return fail("Runtime error: " + (msg[-1] if msg else "unknown error"))
    cases = json.loads(out.split("@@RESULTS@@", 1)[1].strip().splitlines()[0])
    passed = sum(1 for c in cases if c["ok"])
    return {"ok": True, "error": None, "passed": passed, "total": total, "percent": round(100 * passed / total, 1), "cases": cases}
