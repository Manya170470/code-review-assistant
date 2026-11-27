from app import llm
from app.analyzers import parse_unified_diff
from app.graph import run_review


def test_parse_diff_tracks_line_numbers_and_skips_non_python():
    diff = ("--- a/a.py\n+++ b/a.py\n@@ -5,2 +5,3 @@\n ctx\n+added\n more\n"
            "--- a/b.md\n+++ b/b.md\n@@ -1 +1 @@\n+doc\n")
    files = parse_unified_diff(diff)
    assert [f.path for f in files] == ["a.py"]
    assert files[0].lines == [(6, "added")]


def test_workflow_runs_all_steps_in_order():
    r = run_review(code='def f():\n    """d"""\n    return 1\n')
    assert r["steps"] == ["ingest", "static_analysis", "aggregate", "summarize"]


def test_llm_requested_without_key_is_skipped(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = run_review(code="x = 1", use_llm=True)
    assert "llm_review" not in r["steps"]
    assert any("ANTHROPIC_API_KEY" in n for n in r["notes"])


def test_llm_node_runs_when_available_and_merges_findings(monkeypatch):
    from app.schemas import Finding
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(llm, "review_with_llm", lambda files: [
        Finding(file="snippet.py", line=1, rule="LLM_REVIEW", severity="medium",
                category="bug", message="looks off", source="llm")])
    r = run_review(code="x = 1", use_llm=True)
    assert "llm_review" in r["steps"]
    assert any(f.source == "llm" for f in r["findings"])


def test_llm_failure_degrades_gracefully(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(llm, "review_with_llm", lambda files: (_ for _ in ()).throw(RuntimeError("down")))
    r = run_review(code="x = 1", use_llm=True)
    assert r["summary"].verdict in {"approve", "comment"}
    assert any("LLM review failed" in n for n in r["notes"])


def test_duplicate_findings_are_deduplicated():
    r = run_review(code="try:\n    pass\nexcept:\n    pass\n")
    keys = [(f.file, f.line, f.rule) for f in r["findings"]]
    assert len(keys) == len(set(keys))
