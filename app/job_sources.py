"""Read-only Jobicy remote-job search with local match ranking support."""

from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from html.parser import HTMLParser
from career_jobs import CareerJob
from resume_profile import ResumeProfile

SKILL_TERMS = [
    "Python", "SQL", "PostgreSQL", "JavaScript", "TypeScript", "React", "FastAPI",
    "Docker", "REST APIs", "machine learning", "LLMs", "agents", "RAG", "embeddings",
    "semantic search", "vector search", "retrieval", "ranking", "recommendation systems",
    "NLP", "evaluation", "Git", "AWS", "GCP", "Kubernetes", "Redis", "Pandas",
]
JOBICY_CACHE_TTL_SECONDS = 60 * 60
JOBICY_CACHE_MAX_ENTRIES = 16
_jobicy_cache: dict[str, tuple[float, list[CareerJob]]] = {}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str):
        if data.strip():
            self.parts.append(data.strip())


def _plain(value: str | None) -> str:
    parser = _Text()
    parser.feed(html.unescape(value or ""))
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()


def _get_json(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": "VirtualYou/1.0 (resume-based job discovery)", "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 or 500 <= exc.code < 600:
                if attempt < 2:
                    time.sleep(min(2 ** attempt, 3))
                    continue
            raise ValueError(f"Public job feed returned HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < 2:
                time.sleep(min(2 ** attempt, 3))
                continue
            raise ValueError("Could not reach the public job feed. Please retry later.") from exc


def _skills(text: str) -> list[str]:
    found = []
    for term in SKILL_TERMS:
        if re.search(rf"(?<![\w]){re.escape(term)}(?![\w])", text, re.IGNORECASE):
            found.append(term)
    return found


def discover_jobicy_jobs(profile: ResumeProfile) -> list[CareerJob]:
    """Find public remote postings using only extracted role/skill keywords.

    Results are cached in memory for one hour; neither the resume nor the
    extracted profile is sent to Jobicy or persisted by this function.
    """
    keywords: list[str] = []
    current_length = 0
    for value in profile.target_roles + profile.skills:
        keyword = re.sub(r"[^A-Za-z0-9+#. -]", "", value).strip()
        if len(keyword) >= 2 and keyword.casefold() not in {item.casefold() for item in keywords}:
            needed = len(keyword) + (1 if keywords else 0)
            if current_length + needed > 140:
                break
            keywords.append(keyword)
            current_length += needed
        if len(keywords) >= 8:
            break
    tag = ",".join(keywords)
    cache_key = tag.casefold()
    cached = _jobicy_cache.get(cache_key)
    now = time.time()
    if cached and now - cached[0] < JOBICY_CACHE_TTL_SECONDS:
        return cached[1]

    params = {"count": "100"}
    if tag:
        params.update({"tag": tag, "order": "match"})
    url = "https://jobicy.com/api/jobs?" + urllib.parse.urlencode(params)
    payload = _get_json(url)
    if not isinstance(payload, dict) or payload.get("success") is False or not isinstance(payload.get("jobs"), list):
        raise ValueError("Jobicy returned an unexpected job-feed response.")

    jobs: list[CareerJob] = []
    for item in payload["jobs"]:
        native_id = str(item.get("id", "")).strip()
        title = str(item.get("jobTitle", "")).strip()
        if not native_id or not title:
            continue
        description = _plain(item.get("jobDescription") or item.get("jobExcerpt"))
        categories = item.get("jobIndustry") or []
        job_type = item.get("jobType") or []
        metadata_text = " ".join(
            [title, description, " ".join(map(str, categories)), " ".join(map(str, job_type))]
        )
        source_key = f"jobicy:{native_id}"
        source_url = str(item.get("url") or "")
        parsed_url = urllib.parse.urlparse(source_url)
        if parsed_url.scheme != "https" or parsed_url.hostname not in {"jobicy.com", "www.jobicy.com", "jobi.cy"}:
            source_url = ""
        jobs.append(CareerJob(
            job_id=uuid.uuid5(uuid.NAMESPACE_URL, source_key).hex,
            title=title[:200], company=str(item.get("companyName") or "")[:200],
            location=str(item.get("jobGeo") or "Remote; location not specified")[:200],
            work_mode="remote", description=description[:30000] or title,
            preferred_skills=_skills(metadata_text), created_at=str(item.get("pubDate") or ""),
            source_url=source_url,
        ))

    _jobicy_cache[cache_key] = (now, jobs)
    for stale_key, (cached_at, _) in list(_jobicy_cache.items()):
        if now - cached_at >= JOBICY_CACHE_TTL_SECONDS:
            _jobicy_cache.pop(stale_key, None)
    if len(_jobicy_cache) > JOBICY_CACHE_MAX_ENTRIES:
        oldest_key = min(_jobicy_cache, key=lambda key: _jobicy_cache[key][0])
        _jobicy_cache.pop(oldest_key, None)
    return jobs
