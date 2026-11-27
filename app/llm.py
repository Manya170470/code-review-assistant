"""Optional LLM review pass. Skipped automatically when no API key is configured."""
import json
import os
import re
from typing import List

from .analyzers import SourceFile
from .schemas import Finding

MODEL = os.getenv("LLM_MODEL", "claude-sonnet-5-5")
MAX_LINES = 400

PROMPT = """You are a careful senior code reviewer. Review the Python code below (each line is
prefixed with its line number). Report only real bugs, security problems or significant
maintainability issues. Reply with ONLY a JSON array; each item:
{{"line": int, "severity": "low|medium|high", "category": "bug|security|style|maintainability",
  "message": str}}. Reply [] if there is nothing worth flagging.

File: {path}
{code}"""


def is_available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def _parse(text: str, path: str) -> List[Finding]:
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if not match:
        return []
    out: List[Finding] = []
    for item in json.loads(match.group(0)):
        try:
            out.append(Finding(file=path, line=int(item["line"]), rule="LLM_REVIEW",
                               severity=item["severity"], category=item["category"],
                               message=str(item["message"]), source="llm"))
        except (KeyError, ValueError, TypeError):
            continue                             # ignore malformed items
    return out


def review_with_llm(files: List[SourceFile]) -> List[Finding]:
    import anthropic                             # lazy import: only needed when enabled

    client = anthropic.Anthropic()
    findings: List[Finding] = []
    for f in files:
        code = "\n".join(f"{n}: {t}" for n, t in f.lines[:MAX_LINES])
        resp = client.messages.create(
            model=MODEL, max_tokens=1500,
            messages=[{"role": "user", "content": PROMPT.format(path=f.path, code=code)}],
        )
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        findings += _parse(text, f.path)
    return findings
