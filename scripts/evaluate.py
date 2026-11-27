"""Evaluate the reviewer on the 5 labelled PR diffs in eval/prs (precision / recall per PR)."""
import json
import sys
from pathlib import Path

from app.graph import run_review

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "eval"


def evaluate() -> dict:
    expected = json.loads((EVAL_DIR / "expected.json").read_text())
    rows, tp_all, fp_all, fn_all = [], 0, 0, 0
    for name, want in expected.items():
        diff = (EVAL_DIR / "prs" / name).read_text()
        got = {f.rule for f in run_review(diff=diff)["findings"]}
        want = set(want)
        tp, fp, fn = len(got & want), len(got - want), len(want - got)
        tp_all, fp_all, fn_all = tp_all + tp, fp_all + fp, fn_all + fn
        rows.append({"pr": name, "expected": sorted(want), "found": sorted(got), "tp": tp, "fp": fp, "fn": fn})
    precision = tp_all / (tp_all + fp_all) if tp_all + fp_all else 1.0
    recall = tp_all / (tp_all + fn_all) if tp_all + fn_all else 1.0
    return {"prs": rows, "precision": precision, "recall": recall, "num_prs": len(rows)}


def to_markdown(r: dict) -> str:
    out = [f"### Evaluation on {r['num_prs']} pull requests", "",
           "| PR | Expected | Found | TP | FP | FN |", "|---|---|---|---|---|---|"]
    out += [f"| {p['pr']} | {', '.join(p['expected']) or '-'} | {', '.join(p['found']) or '-'} "
            f"| {p['tp']} | {p['fp']} | {p['fn']} |" for p in r["prs"]]
    out += ["", f"**Precision:** {r['precision']:.0%} &nbsp; **Recall:** {r['recall']:.0%}"]
    return "\n".join(out)


if __name__ == "__main__":
    result = evaluate()
    print(to_markdown(result))
    sys.exit(0 if result["precision"] >= 0.8 and result["recall"] >= 0.8 else 1)
