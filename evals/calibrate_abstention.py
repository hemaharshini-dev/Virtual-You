"""Sweep candidate reranker thresholds over a labeled retrieval result."""

import argparse
import json
from pathlib import Path

RESULTS_DIR = Path(__file__).parent / "results"


def candidate_thresholds(scores: list[float]) -> list[float]:
    unique = sorted(set(scores))
    if not unique:
        return []
    candidates = [unique[0] - 1e-6]
    candidates.extend((left + right) / 2 for left, right in zip(unique, unique[1:]))
    candidates.append(unique[-1] + 1e-6)
    return candidates


def score_threshold(per_question: list[dict], threshold: float) -> dict:
    counts = {"tp": 0, "fn": 0, "fp": 0, "tn": 0}
    for question in per_question:
        score = question.get("confidence_score")
        if score is None:
            continue
        actual_unknown = question.get("type") == "unanswerable"
        predicted_unknown = score < threshold
        if actual_unknown and predicted_unknown:
            counts["tp"] += 1
        elif actual_unknown:
            counts["fn"] += 1
        elif predicted_unknown:
            counts["fp"] += 1
        else:
            counts["tn"] += 1

    sensitivity = counts["tp"] / (counts["tp"] + counts["fn"]) if counts["tp"] + counts["fn"] else 0.0
    specificity = counts["tn"] / (counts["tn"] + counts["fp"]) if counts["tn"] + counts["fp"] else 0.0
    total = sum(counts.values())
    return {
        "threshold": threshold,
        "balanced_accuracy": (sensitivity + specificity) / 2,
        "sensitivity": sensitivity,
        "specificity": specificity,
        "accuracy": (counts["tp"] + counts["tn"]) / total if total else 0.0,
        **counts,
    }


def load_result(result_path: Path | None) -> tuple[Path, dict]:
    if result_path:
        path = result_path
    else:
        files = sorted(RESULTS_DIR.glob("*.json"), reverse=True)
        path = None
        for item in files:
            candidate = json.loads(item.read_text(encoding="utf-8"))
            has_scores = all("confidence_score" in question for question in candidate.get("per_question", []))
            if (
                candidate.get("storage_mode") == "isolated-demo"
                and candidate.get("corpus_version") == "alex-demo-v2"
                and candidate.get("use_reranker")
                and candidate.get("metric_version") == 2
                and has_scores
            ):
                path = item
                break
        if path is None:
            raise SystemExit("No current isolated reranker result found. Run: python evals/run_eval.py --isolated --label abstention-calibration")
    return path, json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", type=Path, help="Evaluation JSON containing per-question confidence_score values.")
    args = parser.parse_args()
    path, run = load_result(args.result)
    if not run.get("use_reranker"):
        raise SystemExit("Choose a run with the reranker enabled; RRF scores need a separately calibrated threshold.")

    scored = [item for item in run.get("per_question", []) if item.get("confidence_score") is not None]
    unknown_count = sum(item.get("type") == "unanswerable" for item in scored)
    answerable_count = len(scored) - unknown_count
    if not unknown_count or not answerable_count:
        raise SystemExit("The result must include both answerable and unanswerable questions with confidence scores.")

    candidates = [score_threshold(scored, threshold) for threshold in candidate_thresholds([item["confidence_score"] for item in scored])]
    best = max(candidates, key=lambda item: (item["balanced_accuracy"], item["specificity"], -abs(item["threshold"])))
    print(f"Source run: {path.name} ({run.get('label', 'unlabeled')})")
    print(f"Calibration examples: {answerable_count} answerable, {unknown_count} unanswerable")
    print("Best in-sample candidate (do not treat as validated performance):")
    print(f"  ABSTAIN_THRESHOLD={best['threshold']:.6f}")
    print(f"  balanced accuracy={best['balanced_accuracy']:.3f}; sensitivity={best['sensitivity']:.3f}; specificity={best['specificity']:.3f}")
    print(f"  TP={best['tp']} FN={best['fn']} FP={best['fp']} TN={best['tn']}")
    print("This threshold is tuned on the same small synthetic set. Add a separate held-out set before relying on it.")


if __name__ == "__main__":
    main()
