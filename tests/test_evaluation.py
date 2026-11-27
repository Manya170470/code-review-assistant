from scripts.evaluate import evaluate


def test_reviewer_meets_quality_bar_on_five_prs():
    r = evaluate()
    assert r["num_prs"] == 5
    assert r["precision"] >= 0.8 and r["recall"] >= 0.8
