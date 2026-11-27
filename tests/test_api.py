import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, raise_server_exceptions=False)

BAD_CODE = '''
import subprocess

def run(cmd, items=[]):
    try:
        subprocess.run(cmd, shell=True)
    except:
        print("failed")
    return eval("1+1")
'''

CLEAN_CODE = '''
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
'''

DIFF = """diff --git a/x.py b/x.py
--- a/x.py
+++ b/x.py
@@ -1,2 +1,4 @@
 import os
+try:
+    pass
+except:
+    pass
"""

FINDING_KEYS = {"file", "line", "rule", "severity", "category", "message", "source"}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_review_code_flags_issues():
    r = client.post("/review", json={"code": BAD_CODE})
    assert r.status_code == 200
    rules = {f["rule"] for f in r.json()["findings"]}
    assert {"BARE_EXCEPT", "SHELL_TRUE", "EVAL_EXEC", "MUTABLE_DEFAULT", "PRINT_DEBUG"} <= rules


def test_review_output_format():
    body = client.post("/review", json={"code": BAD_CODE}).json()
    assert set(body) == {"findings", "summary", "steps", "notes"}
    for f in body["findings"]:
        assert set(f) == FINDING_KEYS
        assert f["severity"] in {"low", "medium", "high"}
        assert f["category"] in {"bug", "security", "style", "maintainability"}
        assert isinstance(f["line"], int) and f["line"] >= 1
    s = body["summary"]
    assert s["total"] == len(body["findings"])
    assert s["verdict"] == "request_changes"
    assert s["markdown"].startswith("## 🤖 Automated Code Review")
    assert body["steps"] == ["ingest", "static_analysis", "aggregate", "summarize"]


def test_clean_code_is_approved():
    body = client.post("/review", json={"code": CLEAN_CODE}).json()
    assert body["findings"] == [] and body["summary"]["verdict"] == "approve"


def test_review_diff_reports_new_file_line_numbers():
    body = client.post("/review", json={"diff": DIFF}).json()
    bare = [f for f in body["findings"] if f["rule"] == "BARE_EXCEPT"]
    assert bare and bare[0]["file"] == "x.py" and bare[0]["line"] == 4


def test_min_severity_filters_findings():
    body = client.post("/review", json={"code": BAD_CODE, "min_severity": "high"}).json()
    assert body["findings"] and all(f["severity"] == "high" for f in body["findings"])


def test_syntax_error_is_reported_not_crashed():
    body = client.post("/review", json={"code": "def broken(:\n  pass"}).json()
    assert any(f["rule"] == "SYNTAX_ERROR" for f in body["findings"])


def test_non_python_diff_gives_note():
    diff = "--- a/README.md\n+++ b/README.md\n@@ -1 +1,2 @@\n a\n+b\n"
    r = client.post("/review", json={"diff": diff})
    assert r.status_code == 200
    assert r.json()["findings"] == [] and r.json()["notes"]
    assert r.json()["steps"] == ["ingest", "summarize"]      # conditional route skips analysis


# ---- error handling ----
@pytest.mark.parametrize("payload", [
    {},                                          # nothing supplied
    {"code": "x = 1", "diff": "+++ b/a.py"},     # both supplied
    {"code": "   "},                             # blank
    {"code": "x = 1", "min_severity": "urgent"}, # bad enum
    {"code": 123},                               # wrong type
    {"code": "x" * 200_001},                     # too large
])
def test_invalid_requests_return_422(payload):
    r = client.post("/review", json=payload)
    assert r.status_code == 422 and "detail" in r.json()


def test_unknown_route_404_and_wrong_method_405():
    assert client.get("/nope").status_code == 404
    assert client.get("/review").status_code == 405


def test_internal_failure_returns_clean_500(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "run_review", lambda **_: (_ for _ in ()).throw(RuntimeError("boom")))
    r = client.post("/review", json={"code": "x = 1"})
    assert r.status_code == 500 and r.json() == {"detail": "Internal error while reviewing code."}
