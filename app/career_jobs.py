"""Temporary job cards and deterministic resume-to-job ranking."""

import re
from typing import Literal

from pydantic import BaseModel, Field

from resume_profile import ResumeProfile


class CareerJob(BaseModel):
    job_id: str
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    work_mode: Literal["remote", "hybrid", "on-site", "unspecified"] = "unspecified"
    description: str = Field(min_length=1, max_length=30000)
    required_skills: list[str] = Field(default_factory=list, max_length=100)
    preferred_skills: list[str] = Field(default_factory=list, max_length=100)
    created_at: str = Field(default="")
    source_url: str = Field(default="")


def _normalise(value: str) -> str:
    value = re.sub(r"[^a-z0-9+#.]+", " ", value.casefold()).strip()
    aliases = {"py": "python", "postgres": "postgresql", "js": "javascript", "ts": "typescript"}
    return aliases.get(value, value)


def _coverage(wanted: list[str], available: list[str]) -> tuple[float, list[str], list[str]]:
    wanted_by_key = {_normalise(item): item for item in wanted if _normalise(item)}
    available_by_key = {_normalise(item): item for item in available if _normalise(item)}
    matched_keys = set(wanted_by_key) & set(available_by_key)
    matched = [wanted_by_key[key] for key in wanted_by_key if key in matched_keys]
    missing = [wanted_by_key[key] for key in wanted_by_key if key not in matched_keys]
    return (len(matched_keys) / len(wanted_by_key) if wanted_by_key else 0.0, matched, missing)


def rank_jobs(profile: ResumeProfile, jobs: list[CareerJob]) -> list[dict]:
    """Rank job listings with local, explainable profile and keyword matching."""
    ranked = []
    for job in jobs:
        required_score, matched_required, missing_required = _coverage(job.required_skills, profile.skills)
        preferred_score, matched_preferred, _ = _coverage(job.preferred_skills, profile.skills)
        dimensions: list[tuple[str, float, float]] = []
        if job.required_skills:
            dimensions.append(("required_skill_coverage", required_score, 0.65))
        if job.preferred_skills:
            dimensions.append(("preferred_skill_coverage", preferred_score, 0.15))

        if profile.target_roles:
            title = _normalise(job.title)
            role_score = max((1.0 if _normalise(role) in title or title in _normalise(role) else 0.0 for role in profile.target_roles), default=0.0)
            dimensions.append(("target_role_match", role_score, 0.12))

        if job.work_mode != "unspecified" and profile.work_modes:
            dimensions.append(("work_mode_match", float(job.work_mode in profile.work_modes), 0.04))
        if job.location and profile.preferred_locations:
            location_match = (
                job.work_mode == "remote" and any(term in job.location.casefold() for term in ("anywhere", "worldwide", "global"))
            ) or any(_normalise(location) in _normalise(job.location) for location in profile.preferred_locations)
            dimensions.append(("location_match", float(location_match), 0.04))

        total_weight = sum(weight for _, _, weight in dimensions)
        score = sum(value * weight for _, value, weight in dimensions) / total_weight if total_weight else 0.0
        ranked.append({
            "job": job,
            "score": round(score * 100, 1),
            "components": {name: round(value * 100, 1) for name, value, _ in dimensions},
            "matched_required_skills": matched_required,
            "missing_required_skills": missing_required,
            "matched_preferred_skills": matched_preferred,
        })

    return sorted(ranked, key=lambda item: (item["score"], item["job"].created_at), reverse=True)
