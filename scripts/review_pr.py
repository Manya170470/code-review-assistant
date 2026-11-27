"""CI entry point: review a PR diff file and write Markdown feedback.

    python -m scripts.review_pr pr.diff --output review.md [--use-llm] [--fail-on high]
"""
import argparse
import os
import sys
from pathlib import Path

from app.graph import run_review


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("diff", help="Path to a unified diff")
    p.add_argument("--output", default="review.md")
    p.add_argument("--use-llm", action="store_true")
    p.add_argument("--fail-on", choices=["high", "never"], default="never")
    args = p.parse_args()

    diff = Path(args.diff).read_text()
    if not diff.strip():
        md, verdict = "## 🤖 Automated Code Review\n\nNo Python changes to review.", "approve"
    else:
        result = run_review(diff=diff, use_llm=args.use_llm)
        md, verdict = result["summary"].markdown, result["summary"].verdict

    Path(args.output).write_text(md)
    print(md)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write(md + "\n")
    return 1 if args.fail_on == "high" and verdict == "request_changes" else 0


if __name__ == "__main__":
    sys.exit(main())
