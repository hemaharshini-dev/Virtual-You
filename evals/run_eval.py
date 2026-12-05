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
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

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


def run_eval(
    retrieve,
    use_reranker: bool = True,
    label: str = "",
    storage_mode: str = "current",
    abstain_threshold: float | None = None,
) -> dict:
    golden = json.loads(GOLDEN_PATH.read_text())

    r1_scores, r3_scores, r5_scores, mrr_scores = [], [], [], []
    abstention_counts = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    abstention_evaluated = use_reranker or abstain_threshold is not None
    per_question = []

    for item in golden:
        result = retrieve(
            item["question"], top_k=5, use_reranker=use_reranker,
            abstain_threshold=abstain_threshold,
        )
        confidence = {
            "confidence_score": result.get("confidence_score"),
            "confidence_method": result.get("confidence_method"),
        }
        retrieved_doc_ids = [c["doc_id"] for c in result["chunks"]]
        expected = item.get("expected_doc_ids", [])
        is_unanswerable = item.get("expected_abstain", False)
        predicted_abstain = bool(result["low_confidence"])
        if abstention_evaluated:
            if is_unanswerable and predicted_abstain:
                abstention_counts["tp"] += 1
            elif is_unanswerable:
                abstention_counts["fn"] += 1
            elif predicted_abstain:
                abstention_counts["fp"] += 1
            else:
                abstention_counts["tn"] += 1

        if is_unanswerable:
            per_question.append({
                "id": item["id"], "type": item["type"],
                "question": item["question"],
                "abstained": predicted_abstain,
                "correct_abstain": predicted_abstain if abstention_evaluated else None,
                "abstention_evaluated": abstention_evaluated,
                **confidence,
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
            "abstained": predicted_abstain,
            "correct_abstain": not predicted_abstain if abstention_evaluated else None,
            "abstention_evaluated": abstention_evaluated,
            **confidence,
        })

    def avg(lst): return round(sum(lst) / len(lst), 4) if lst else 0.0

    abstention_precision = (
        abstention_counts["tp"] / (abstention_counts["tp"] + abstention_counts["fp"])
        if abstention_counts["tp"] + abstention_counts["fp"] else 0.0
    ) if abstention_evaluated else None
    abstention_recall = (
        abstention_counts["tp"] / (abstention_counts["tp"] + abstention_counts["fn"])
        if abstention_counts["tp"] + abstention_counts["fn"] else 0.0
    ) if abstention_evaluated else None
    abstention_f1 = (
        2 * abstention_precision * abstention_recall / (abstention_precision + abstention_recall)
        if abstention_evaluated and abstention_precision + abstention_recall else 0.0
    ) if abstention_evaluated else None
    abstention_accuracy = (
        (abstention_counts["tp"] + abstention_counts["tn"]) / sum(abstention_counts.values())
        if abstention_evaluated and sum(abstention_counts.values()) else None
    )
    metrics = {
        "recall@1":          avg(r1_scores),
        "recall@3":          avg(r3_scores),
        "recall@5":          avg(r5_scores),
        "mrr":               avg(mrr_scores),
        "abstention_accuracy": round(abstention_accuracy, 4) if abstention_accuracy is not None else None,
        "abstention_precision": round(abstention_precision, 4) if abstention_precision is not None else None,
        "abstention_recall": round(abstention_recall, 4) if abstention_recall is not None else None,
        "abstention_f1": round(abstention_f1, 4) if abstention_f1 is not None else None,
    }

    run = {
        "timestamp":   datetime.now(timezone.utc).isoformat(),
        "label":       label or ("reranker=on" if use_reranker else "reranker=off"),
        "storage_mode": storage_mode,
        "corpus_version": "alex-demo-v2" if storage_mode == "isolated-demo" else None,
        "metric_version": 2,
        "use_reranker": use_reranker,
        "abstain_threshold": abstain_threshold if abstain_threshold is not None else (float(os.environ.get("ABSTAIN_THRESHOLD", "-10.0")) if use_reranker else None),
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
        print(f"  abstain acc {m['abstention_accuracy']:.4f}")
        print(f"  abstain P/R/F1 {m['abstention_precision']:.4f} / {m['abstention_recall']:.4f} / {m['abstention_f1']:.4f}")
        print(f"  threshold  {run['abstain_threshold']}")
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
    parser.add_argument("--abstain-threshold", type=float, default=None, help="Override the reranker confidence threshold for this run.")
    parser.add_argument(
        "--isolated",
        action="store_true",
        help="Build a fresh temporary local index from data/demo without touching configured storage.",
    )
    parser.add_argument("--isolated-child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.isolated and not args.isolated_child:
        # Run the isolated index in a child process so Windows releases Chroma's
        # file handles before TemporaryDirectory removes the scratch index.
        with tempfile.TemporaryDirectory(prefix="virtual-you-eval-") as temp_dir:
            child_env = os.environ.copy()
            child_env["STORAGE_BACKEND"] = "local"
            child_env["VIRTUAL_YOU_CHROMA_PATH"] = str(Path(temp_dir) / "chroma")
            child_env["VIRTUAL_YOU_SQLITE_PATH"] = str(Path(temp_dir) / "fts.db")
            command = [sys.executable, str(Path(__file__).resolve()), "--isolated-child"]
            if args.no_reranker:
                command.append("--no-reranker")
            if args.label:
                command.extend(["--label", args.label])
            if args.abstain_threshold is not None:
                command.extend(["--abstain-threshold", str(args.abstain_threshold)])
            completed = subprocess.run(command, env=child_env, check=False)
            raise SystemExit(completed.returncode)

    if args.isolated_child:
        from ingest import ingest_file

        demo_dir = Path(__file__).parent.parent / "data" / "demo"
        demo_files = sorted([*demo_dir.glob("*.md"), *demo_dir.glob("*.pdf"), *demo_dir.glob("*.txt")])
        if not demo_files:
            parser.error(f"No demo documents found in {demo_dir}")
        for demo_file in demo_files:
            ingest_file(demo_file, defer_summary=True)
        storage_mode = "isolated-demo"
    else:
        storage_mode = "configured"

    from retrieve import retrieve

    run = run_eval(
        retrieve,
        use_reranker=not args.no_reranker,
        label=args.label,
        storage_mode=storage_mode,
        abstain_threshold=args.abstain_threshold,
    )
    print_table(run)
    print(f"Results saved to evals/results/")
