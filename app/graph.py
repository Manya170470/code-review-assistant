"""LangGraph workflow: each review is a multi-step, conditionally routed process.

    ingest ──► static_analysis ──► (llm_review) ──► aggregate ──► summarize
       └────────── no .py files ─────────────────────────────────►┘
"""
import operator
from collections import Counter
from typing import Annotated, List, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from . import llm
from .analyzers import SEVERITY_RANK, SourceFile, analyze_file, parse_unified_diff
from .schemas import Finding, Summary


class ReviewState(TypedDict, total=False):
    code: Optional[str]
    diff: Optional[str]
    filename: str
    use_llm: bool
    min_severity: str
    files: List[SourceFile]
    static_findings: List[Finding]
    llm_findings: List[Finding]
    findings: List[Finding]
    summary: Summary
    steps: Annotated[List[str], operator.add]
    notes: Annotated[List[str], operator.add]


# ---- nodes -----------------------------------------------------------------
def ingest(state: ReviewState) -> dict:
    if state.get("diff"):
        files = parse_unified_diff(state["diff"])
        notes = [] if files else ["No added Python lines found in the diff; nothing to review."]
    else:
        code = state["code"] or ""
        lines = [(i, t) for i, t in enumerate(code.splitlines(), start=1)]
        files, notes = [SourceFile(path=state.get("filename", "snippet.py"), lines=lines, source=code)], []
    return {"files": files, "steps": ["ingest"], "notes": notes}


def static_analysis(state: ReviewState) -> dict:
    found: List[Finding] = []
    for f in state["files"]:
        found += analyze_file(f)
    return {"static_findings": found, "steps": ["static_analysis"]}


def llm_review(state: ReviewState) -> dict:
    try:
        found = llm.review_with_llm(state["files"])
        return {"llm_findings": found, "steps": ["llm_review"]}
    except Exception as exc:                      # LLM failure must never break the review
        return {"llm_findings": [], "steps": ["llm_review"],
                "notes": [f"LLM review failed ({type(exc).__name__}); static results only."]}


def aggregate(state: ReviewState) -> dict:
    notes = []
    if state.get("use_llm") and not llm.is_available():
        notes.append("LLM review requested but ANTHROPIC_API_KEY is not set; skipped.")
    floor = SEVERITY_RANK[state.get("min_severity", "low")]
    seen, merged = set(), []
    for f in state.get("static_findings", []) + state.get("llm_findings", []):
        key = (f.file, f.line, f.rule)
        if key in seen or SEVERITY_RANK[f.severity] < floor:
            continue
        seen.add(key)
        merged.append(f)
    merged.sort(key=lambda f: (f.file, f.line, -SEVERITY_RANK[f.severity]))
    return {"findings": merged, "steps": ["aggregate"], "notes": notes}


def render_markdown(findings: List[Finding], counts: dict, verdict: str, notes: List[str]) -> str:
    icon = {"approve": "✅", "comment": "💬", "request_changes": "❌"}[verdict]
    out = ["## 🤖 Automated Code Review", "",
           f"**Verdict:** {icon} `{verdict}` — {len(findings)} finding(s) "
           f"(high: {counts['high']}, medium: {counts['medium']}, low: {counts['low']})", ""]
    if findings:
        out += ["| Severity | Location | Rule | Message |", "|---|---|---|---|"]
        out += [f"| {f.severity} | `{f.file}:{f.line}` | {f.rule} | {f.message} |" for f in findings]
    else:
        out.append("No issues found. 🎉")
    if notes:
        out += ["", *[f"> ℹ️ {n}" for n in notes]]
    return "\n".join(out)


def summarize(state: ReviewState) -> dict:
    findings = state.get("findings", [])
    c = Counter(f.severity for f in findings)
    counts = {"high": c["high"], "medium": c["medium"], "low": c["low"]}
    verdict = "request_changes" if counts["high"] else "comment" if findings else "approve"
    md = render_markdown(findings, counts, verdict, state.get("notes", []))
    return {"summary": Summary(total=len(findings), by_severity=counts, verdict=verdict, markdown=md),
            "findings": findings, "steps": ["summarize"]}


# ---- routing ---------------------------------------------------------------
def route_after_ingest(state: ReviewState) -> str:
    return "static_analysis" if state["files"] else "summarize"


def route_after_static(state: ReviewState) -> str:
    return "llm_review" if state.get("use_llm") and llm.is_available() else "aggregate"


def build_graph():
    g = StateGraph(ReviewState)
    for name, fn in [("ingest", ingest), ("static_analysis", static_analysis), ("llm_review", llm_review),
                     ("aggregate", aggregate), ("summarize", summarize)]:
        g.add_node(name, fn)
    g.add_edge(START, "ingest")
    g.add_conditional_edges("ingest", route_after_ingest, ["static_analysis", "summarize"])
    g.add_conditional_edges("static_analysis", route_after_static, ["llm_review", "aggregate"])
    g.add_edge("llm_review", "aggregate")
    g.add_edge("aggregate", "summarize")
    g.add_edge("summarize", END)
    return g.compile()


review_graph = build_graph()


def run_review(code: Optional[str] = None, diff: Optional[str] = None, filename: str = "snippet.py",
               use_llm: bool = False, min_severity: str = "low") -> dict:
    return review_graph.invoke({"code": code, "diff": diff, "filename": filename, "use_llm": use_llm,
                                "min_severity": min_severity, "steps": [], "notes": []})
