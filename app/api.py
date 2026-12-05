"""
api.py — FastAPI: /ingest  /query  /evals/results
Routes are registered on an APIRouter and included at both / and /api
so they work in local dev (Vite proxy strips /api) and Docker (no proxy).
"""

import json
import logging
import mimetypes
import tempfile
from uuid import uuid4
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from fastapi import APIRouter, BackgroundTasks, FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ingest import ingest_file, ingest_directory, get_all_summaries, generate_and_save_summary, delete_document, rename_document, parse_doc
from persistence import using_supabase, upload_object, delete_object
from retrieve import retrieve
from generate import generate
from resume_profile import ResumeProfile, WorkMode, extract_resume_profile
from career_jobs import rank_jobs
from job_sources import discover_jobicy_jobs

app = FastAPI(title="Virtual You API")
logger = logging.getLogger(__name__)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

router = APIRouter()

DEMO_DATA_DIR = Path(__file__).parent.parent / "data" / "demo"
LIBRARY_FILES_DIR = Path(__file__).parent.parent / "data" / "private" / "library"
EVALS_RESULTS_DIR = Path(__file__).parent.parent / "evals" / "results"


@router.post("/career/resume/extract", response_model=ResumeProfile)
async def resume_extract(file: UploadFile = File(...)):
    suffix = Path(file.filename or "resume.txt").suffix.lower()
    if suffix not in {".md", ".markdown", ".pdf", ".txt"}:
        raise HTTPException(400, "Resume must be a .md, .pdf, or .txt file.")
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(413, "Resume files must be 20 MB or smaller.")
    if not content:
        raise HTTPException(400, "The selected resume is empty.")

    with tempfile.NamedTemporaryFile(prefix="virtual-you-resume-", suffix=suffix, delete=False) as temp_file:
        temp_file.write(content)
        temp_path = Path(temp_file.name)
    try:
        _, resume_text = parse_doc(temp_path)
    except Exception as exc:
        raise HTTPException(422, "Could not read this resume. Try a text-based PDF, Markdown, or text file.") from exc
    finally:
        temp_path.unlink(missing_ok=True)

    if not resume_text.strip():
        raise HTTPException(422, "No selectable text was found in the resume.")
    try:
        return extract_resume_profile(resume_text)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        logger.exception("Resume keyword extraction failed")
        raise HTTPException(502, "Resume extraction failed. Try again or use a text-based PDF, Markdown, or text file.") from exc


class JobSearchRequest(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=100)
    target_roles: list[str] = Field(default_factory=list, max_length=30)
    preferred_locations: list[str] = Field(default_factory=list, max_length=30)
    work_modes: list[WorkMode] = Field(default_factory=list)


@router.post("/career/jobs/discover")
def career_jobs_discover(request: JobSearchRequest):
    if not request.skills and not request.target_roles:
        raise HTTPException(422, "No job titles or skills were extracted. Try a resume with clearly stated roles and skills.")
    try:
        # Only short matching fields are accepted; names and resume text never
        # enter this endpoint or get forwarded to the public jobs feed.
        profile = ResumeProfile(
            skills=request.skills,
            target_roles=request.target_roles,
            preferred_locations=request.preferred_locations,
            work_modes=request.work_modes,
        )
        matches = rank_jobs(profile, discover_jobicy_jobs(profile))[:30]
        return {"source": "Jobicy", "count": len(matches), "matches": matches}
    except Exception as exc:
        logger.warning("Job discovery failed: %s", type(exc).__name__)
        raise HTTPException(502, "Could not load jobs from the public feed right now. Please retry later.") from exc


# ── /ingest ───────────────────────────────────────────────────────────────────

@router.post("/ingest/demo")
def ingest_demo():
    results = ingest_directory(DEMO_DATA_DIR)
    return {"status": "ok", "files": results}


@router.post("/ingest/upload")
async def ingest_upload(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    filename = file.filename or "upload"
    suffix = Path(filename).suffix.lower()
    if suffix not in {".md", ".pdf", ".txt"}:
        raise HTTPException(400, "Only .md, .pdf, and .txt files are supported.")
    safe_filename = Path(filename.replace("\\", "/")).name
    content = await file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(413, "Files must be 50 MB or smaller.")
    object_key = f"{uuid4().hex}{suffix}"
    is_cloud = using_supabase()
    if is_cloud:
        content_type = mimetypes.guess_type(safe_filename)[0] or "application/octet-stream"
        upload_object(object_key, content, content_type)
        with tempfile.NamedTemporaryFile(prefix="virtual-you-", suffix=suffix, delete=False) as temp_file:
            temp_file.write(content)
            stored_path = Path(temp_file.name)
        stored_name = object_key
    else:
        stored_path = LIBRARY_FILES_DIR / f"{object_key[:-len(suffix)]}_{Path(safe_filename).stem}{suffix}"
        LIBRARY_FILES_DIR.mkdir(parents=True, exist_ok=True)
        stored_path.write_bytes(content)
        stored_name = stored_path.name
    try:
        result = ingest_file(
            stored_path,
            display_name=filename,
            defer_summary=True,
            stored_name=stored_name,
        )
    except Exception:
        if is_cloud:
            delete_object(object_key)
        else:
            stored_path.unlink(missing_ok=True)
        raise
    finally:
        if is_cloud:
            stored_path.unlink(missing_ok=True)
    background_tasks.add_task(
        generate_and_save_summary,
        result["doc_id"],
        filename,
        result["summary_text"],
        stored_name,
    )
    return {
        "status":   "ok",
        "doc_id":  result["doc_id"],
        "filename": filename,
        "chunks":   len(result["chunks"]),
        "summary":  result["summary"],
    }


@router.get("/library/summaries")
def library_summaries():
    return get_all_summaries()


class RenameRequest(BaseModel):
    doc_id: str
    filename: str


class DeleteRequest(BaseModel):
    doc_id: str


@router.post("/library/rename")
def library_rename(req: RenameRequest):
    rename_document(req.doc_id, req.filename)
    return {"status": "ok"}


@router.post("/library/delete")
def library_delete(req: DeleteRequest):
    # Deletion is idempotent: clean any remaining index rows even when an
    # older upload has no library_docs row, and let the UI remove its card.
    delete_document(req.doc_id)
    return {"status": "ok"}


# ── /query ────────────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    query: str
    top_k: int = 5
    stream: bool = True
    backend: str = "auto"


@router.post("/query")
def query(req: QueryRequest):
    result = retrieve(req.query, top_k=req.top_k)
    chunks = result["chunks"]
    low_confidence = result["low_confidence"]

    sources = [
        {
            "index":   i + 1,
            "doc_id":  c["doc_id"],
            "section": c["section"],
            "text":    c["text"],
            "score":   round(c.get("rerank_score", c.get("rrf_score", 0)), 4),
        }
        for i, c in enumerate(chunks)
    ]

    if req.stream:
        def event_stream():
            yield f"data: {json.dumps({'type': 'sources', 'sources': sources})}\n\n"
            has_answer_text = False
            try:
                for token in generate(req.query, chunks, low_confidence, stream=True, backend=req.backend):
                    if token:
                        has_answer_text = True
                        yield f"data: {json.dumps({'type': 'token', 'text': token})}\n\n"
                if not has_answer_text:
                    yield f"data: {json.dumps({'type': 'error', 'message': 'The model finished without returning answer text. Check the API terminal for details.'})}\n\n"
            except Exception:
                logger.exception("Answer generation failed")
                yield f"data: {json.dumps({'type': 'error', 'message': 'Answer generation failed. Check the API terminal for details.'})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'low_confidence': low_confidence})}\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    answer = "".join(generate(req.query, chunks, low_confidence, stream=False, backend=req.backend))
    return {"answer": answer, "sources": sources, "low_confidence": low_confidence}


# ── /evals/results ────────────────────────────────────────────────────────────

@router.get("/evals/results")
def evals_results():
    if not EVALS_RESULTS_DIR.exists():
        return []
    return [json.loads(f.read_text()) for f in sorted(EVALS_RESULTS_DIR.glob("*.json"))]


@router.get("/evals/results/latest")
def evals_latest():
    files = sorted(EVALS_RESULTS_DIR.glob("*.json")) if EVALS_RESULTS_DIR.exists() else []
    if not files:
        raise HTTPException(404, "No eval results found.")
    return json.loads(files[-1].read_text())


# Include routes at /api — matches both local dev (Vite forwards /api as-is) and Docker
app.include_router(router, prefix="/api")


# ── serve built frontend (production only) ───────────────────────────────────

WEB_DIST = Path(__file__).parent.parent / "web" / "dist"
if WEB_DIST.exists():
    from fastapi.responses import FileResponse
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404)
        file = WEB_DIST / full_path
        if file.is_file():
            return FileResponse(file)
        return FileResponse(WEB_DIST / "index.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)
