"""Evaluate the deterministic career-job ranker on synthetic relevance labels."""

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

from career_jobs import CareerJob, rank_jobs
from resume_profile import ResumeProfile

GOLDEN_PATH = Path(__file__).parent / "job_match_golden.json"


def precision_at_k(ranked_ids: list[str], relevance: dict[str, int], k: int, threshold: int = 2) -> float:
    top = ranked_ids[:k]
    if not top:
        return 0.0
    return sum(relevance.get(job_id, 0) >= threshold for job_id in top) / k


def recall_at_k(ranked_ids: list[str], relevance: dict[str, int], k: int, threshold: int = 2) -> float:
    relevant = {job_id for job_id, grade in relevance.items() if grade >= threshold}
    if not relevant:
        return 1.0
    return len(relevant & set(ranked_ids[:k])) / len(relevant)


def ndcg_at_k(ranked_ids: list[str], relevance: dict[str, int], k: int) -> float:
    def dcg(grades: list[int]) -> float:
        return sum((2**grade - 1) / math.log2(index + 2) for index, grade in enumerate(grades))

    actual = dcg([relevance.get(job_id, 0) for job_id in ranked_ids[:k]])
    ideal = dcg(sorted(relevance.values(), reverse=True)[:k])
    return actual / ideal if ideal else 0.0


def evaluate() -> dict:
    cases = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    metric_rows = []
    for case in cases:
        profile = ResumeProfile.model_validate(case["profile"])
        jobs = [CareerJob.model_validate(item) for item in case["jobs"]]
        ranked = rank_jobs(profile, jobs)
        ranked_ids = [item["job"].job_id for item in ranked]
        relevance = case["relevance"]
        metrics = {
            "precision@1": precision_at_k(ranked_ids, relevance, 1),
            "precision@3": precision_at_k(ranked_ids, relevance, 3),
            "recall@3": recall_at_k(ranked_ids, relevance, 3),
            "ndcg@3": ndcg_at_k(ranked_ids, relevance, 3),
        }
        metric_rows.append(metrics)
        print(f"{case['case_id']}: " + " > ".join(ranked_ids))

    averages = {
        key: round(sum(row[key] for row in metric_rows) / len(metric_rows), 4)
        for key in metric_rows[0]
    } if metric_rows else {}
    print("Macro averages:")
    for key, value in averages.items():
        print(f"  {key}: {value:.4f}")
    print("Synthetic fixture only; review labels and add cases before drawing conclusions.")
    return {"metrics": averages, "cases": len(cases)}


if __name__ == "__main__":
    evaluate()
