"""
faithfulness.py — claim-level faithfulness judge via Groq, with caching
Splits answer into claims, judges each against cited chunks, reports % supported.

Usage:
    python faithfulness.py --questions 10
"""

import os
import re
import sys
import json
import hashlib
import argparse
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

from retrieve import retrieve
from generate import generate

CACHE_PATH = Path(__file__).parent / "faithfulness_cache.json"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

JUDGE_PROMPT = """You are a faithfulness judge. Given a claim and a set of source chunks, determine if the claim is supported.

Respond with exactly one word: "supported", "unsupported", or "partial".

Claim: {claim}

Sources:
{sources}"""


def load_cache() -> dict:
    if CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text())
    return {}


def save_cache(cache: dict) -> None:
    CACHE_PATH.write_text(json.dumps(cache, indent=2))


def cache_key(claim: str, sources_text: str) -> str:
    return hashlib.md5(f"{claim}::{sources_text}".encode()).hexdigest()


def split_into_claims(answer: str) -> list[str]:
    """Split answer into individual sentences as claims."""
    sentences = re.split(r"(?<=[.!?])\s+", answer.strip())
    return [s.strip() for s in sentences if len(s.strip()) > 20]


def judge_claim(claim: str, chunks: list[dict], cache: dict) -> str:
    sources_text = "\n\n".join(
        f"[{i+1}] {c['doc_id']} > {c['section']}\n{c['text'][:400]}"
        for i, c in enumerate(chunks)
    )
    key = cache_key(claim, sources_text)
    if key in cache:
        return cache[key]

    prompt = JUDGE_PROMPT.format(claim=claim, sources=sources_text)
    messages = [
        {"role": "system", "content": "You are a faithfulness judge. Respond with one word only."},
        {"role": "user", "content": prompt},
    ]

    from groq import Groq
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    resp = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=messages,
        temperature=0.0,
        max_tokens=5,
    )
    verdict = resp.choices[0].message.content.strip().lower()
    if verdict not in {"supported", "unsupported", "partial"}:
        verdict = "unsupported"

    cache[key] = verdict
    save_cache(cache)
    return verdict


def evaluate_faithfulness(questions: list[str]) -> dict:
    cache = load_cache()
    results = []

    for question in questions:
        result = retrieve(question, top_k=5)
        chunks = result["chunks"]
        if result["low_confidence"] or not chunks:
            results.append({
                "question": question,
                "answer": "abstained",
                "claims": [],
                "verdicts": [],
                "score": None,
            })
            continue

        answer = "".join(generate(question, chunks, stream=False))
        claims = split_into_claims(answer)
        verdicts = [judge_claim(c, chunks, cache) for c in claims]

        supported = sum(1 for v in verdicts if v == "supported")
        partial = sum(1 for v in verdicts if v == "partial")
        score = (supported + 0.5 * partial) / len(verdicts) if verdicts else None

        results.append({
            "question": question,
            "answer": answer,
            "claims": claims,
            "verdicts": verdicts,
            "score": round(score, 4) if score is not None else None,
        })
        print(f"  [ok] {question[:60]}  -> score: {score:.2f}" if score else f"  [-] {question[:60]}  -> abstained")

    scored = [r for r in results if r["score"] is not None]
    avg_score = round(sum(r["score"] for r in scored) / len(scored), 4) if scored else None

    run = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "avg_faithfulness": avg_score,
        "n_questions": len(questions),
        "n_scored": len(scored),
        "results": results,
    }

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    out_path = RESULTS_DIR / f"faithfulness_{ts}.json"
    out_path.write_text(json.dumps(run, indent=2))
    print(f"\n  Average faithfulness: {avg_score}")
    return run


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", type=int, default=10)
    args = parser.parse_args()

    import json as _json
    golden_path = Path(__file__).parent / "golden.json"
    golden = _json.loads(golden_path.read_text())
    answerable = [q["question"] for q in golden if not q.get("expected_abstain")]
    subset = answerable[: args.questions]

    print(f"Running faithfulness eval on {len(subset)} questions...\n")
    evaluate_faithfulness(subset)
