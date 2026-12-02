"""
run_eval.py — retrieval evaluation harness
Metrics: recall@1/3/5, MRR, abstention accuracy
Output: evals/results/<timestamp>.json + printed table

Usage:
    python run_eval.py
    python run_eval.py --no-reranker
    python run_eval.py --chunk-size 256
"""

import sys
import json
import argparse
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

from retrieve import retrieve

GOLDEN_PATH = Path(__file__).parent / "golden.json"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)


def recall_at_k(retrieved_ids: list[str], expected_ids: list[str], k: int) -> float:
    """
    Recall@k: fraction of expected doc_ids that appear in the top-k retrieved doc_ids.
    Capped at 1.0 — a doc appearing multiple times in top-k still counts once.
    """
    if not expected_ids:
        return 1.0  # unanswerable — handled separately
    retrieved_set = set(retrieved_ids[:k])
    hits = sum(1 for doc_id in expected_ids if doc_id in retrieved_set)
    return min(hits / len(expected_ids), 1.0)


def reciprocal_rank(retrieved_ids: list[str], expected_ids: list[str]) -> float:
    if not expected_ids:
        return 0.0
    for rank, cid in enumerate(retrieved_ids, 1):
        if cid in expected_ids:
            return 1.0 / rank
    return 0.0


def run_eval(use_reranker: bool = True, label: str = "") -> dict:
    golden = json.loads(GOLDEN_PATH.read_text())

    r1_scores, r3_scores, r5_scores, mrr_scores = [], [], [], []
    abstain_correct, abstain_total = 0, 0
    per_question = []

    for item in golden:
        result = retrieve(item["question"], top_k=5, use_reranker=use_reranker)
        retrieved_doc_ids = [c["doc_id"] for c in result["chunks"]]
        expected = item.get("expected_doc_ids", [])
        is_unanswerable = item.get("expected_abstain", False)

        if is_unanswerable:
            abstain_total += 1
            if result["low_confidence"]:
                abstain_correct += 1
            per_question.append({
                "id": item["id"], "type": item["type"],
                "question": item["question"],
                "abstained": result["low_confidence"],
                "correct_abstain": result["low_confidence"],
            })
            continue

        r1 = recall_at_k(retrieved_doc_ids, expected, 1)
        r3 = recall_at_k(retrieved_doc_ids, expected, 3)
        r5 = recall_at_k(retrieved_doc_ids, expected, 5)
        mrr = reciprocal_rank(retrieved_doc_ids, expected)

        r1_scores.append(r1)
        r3_scores.append(r3)
        r5_scores.append(r5)
        mrr_scores.append(mrr)

        per_question.append({
            "id": item["id"], "type": item["type"],
            "question": item["question"],
            "retrieved_doc_ids": retrieved_doc_ids,
            "expected_doc_ids": expected,
            "recall@1": r1, "recall@3": r3, "recall@5": r5, "mrr": mrr,
        })

    def avg(lst): return round(sum(lst) / len(lst), 4) if lst else 0.0

    metrics = {
        "recall@1":          avg(r1_scores),
        "recall@3":          avg(r3_scores),
        "recall@5":          avg(r5_scores),
        "mrr":               avg(mrr_scores),
        "abstention_accuracy": round(abstain_correct / abstain_total, 4) if abstain_total else None,
    }

    run = {
        "timestamp":   datetime.now(timezone.utc).isoformat(),
        "label":       label or ("reranker=on" if use_reranker else "reranker=off"),
        "use_reranker": use_reranker,
        "metrics":     metrics,
        "per_question": per_question,
    }

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    out_path = RESULTS_DIR / f"{ts}.json"
    out_path.write_text(json.dumps(run, indent=2))

    return run


def print_table(run: dict) -> None:
    m = run["metrics"]
    print(f"\n{'='*50}")
    print(f"  Run: {run['label']}  ({run['timestamp'][:19]})")
    print(f"{'='*50}")
    print(f"  recall@1   {m['recall@1']:.4f}")
    print(f"  recall@3   {m['recall@3']:.4f}")
    print(f"  recall@5   {m['recall@5']:.4f}")
    print(f"  MRR        {m['mrr']:.4f}")
    if m["abstention_accuracy"] is not None:
        print(f"  abstention {m['abstention_accuracy']:.4f}")
    print(f"{'='*50}\n")

    failures = [q for q in run["per_question"] if q.get("recall@5", 1.0) == 0.0]
    if failures:
        print(f"  Failures (recall@5 = 0):")
        for q in failures:
            print(f"    [{q['id']}] {q['question'][:70]}")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-reranker", action="store_true")
    parser.add_argument("--label", default="")
    args = parser.parse_args()

    run = run_eval(use_reranker=not args.no_reranker, label=args.label)
    print_table(run)
    print(f"Results saved to evals/results/")
