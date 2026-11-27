"""FastAPI service exposing the code-review agent as a REST API."""
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .graph import run_review
from .schemas import ReviewRequest, ReviewResponse

logger = logging.getLogger("review-api")
app = FastAPI(title="Agentic Code Review Assistant", version="1.0.0")


@app.exception_handler(Exception)
async def unhandled_error(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal error while reviewing code."})


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/review", response_model=ReviewResponse)
def review(req: ReviewRequest) -> ReviewResponse:
    """Review a Python file (`code`) or a pull-request diff (`diff`)."""
    result = run_review(code=req.code, diff=req.diff, filename=req.filename,
                        use_llm=req.use_llm, min_severity=req.min_severity)
    return ReviewResponse(findings=result["findings"], summary=result["summary"],
                          steps=result["steps"], notes=result["notes"])
