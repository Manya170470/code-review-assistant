"""Request/response models for the review API."""
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

Severity = Literal["low", "medium", "high"]
Category = Literal["bug", "security", "style", "maintainability"]
Verdict = Literal["approve", "comment", "request_changes"]


class ReviewRequest(BaseModel):
    code: Optional[str] = Field(None, max_length=200_000, description="A full Python source file.")
    diff: Optional[str] = Field(None, max_length=500_000, description="A unified diff (e.g. from a PR).")
    filename: str = Field("snippet.py", max_length=255, description="Name used when reviewing `code`.")
    use_llm: bool = Field(False, description="Add an LLM review pass (needs ANTHROPIC_API_KEY).")
    min_severity: Severity = "low"

    @model_validator(mode="after")
    def exactly_one_input(self) -> "ReviewRequest":
        has_code = bool(self.code and self.code.strip())
        has_diff = bool(self.diff and self.diff.strip())
        if has_code == has_diff:
            raise ValueError("Provide exactly one of 'code' or 'diff'.")
        return self


class Finding(BaseModel):
    file: str
    line: int
    rule: str
    severity: Severity
    category: Category
    message: str
    source: Literal["static", "llm"] = "static"


class Summary(BaseModel):
    total: int
    by_severity: Dict[str, int]
    verdict: Verdict
    markdown: str


class ReviewResponse(BaseModel):
    findings: List[Finding]
    summary: Summary
    steps: List[str] = Field(description="Agent workflow nodes that ran, in order.")
    notes: List[str] = []
