# Virtual You

## Demo

[Watch the Virtual You demo](https://drive.google.com/file/d/1HmpL95h-fJqNWVqYE2z82GuxNKZ0_ams/view?usp=sharing)

A document-grounded assistant with resume-based remote job discovery. It combines semantic and keyword search for document answers with deterministic local ranking of public job listings against an uploaded resume.

Want to run your own copy from GitHub? Follow the local and Docker setup instructions below. Each user configures their own Supabase project; this repository does not host a shared app.

## How it works

```text
PDF / Markdown / text upload
  → persist original in local data/private/library/ or Supabase Storage
  → extract text, split into chunks, embed and index
      ├─ local: ChromaDB vectors + SQLite FTS5/metadata
      └─ Supabase: pgvector + PostgreSQL full-text/metadata

Question → BM25 + vector retrieval → reciprocal-rank fusion
         → cross-encoder reranking → Groq free tier or Ollama answer with citations

Resume upload → temporary profile extraction → public Jobicy remote-job feed
            → local ranking by role, skills, and preferences
```

Local mode stores uploads under `data/private/` and indexes on the machine running the API. Supabase mode stores originals in a private Storage bucket and all document records, summaries, chunks, vectors, and keyword-search data in PostgreSQL. Deleting a Library entry removes its original and indexed data.

## Requirements

- Python 3.11 or newer
- Node.js 22 or newer and npm
- A Groq API key, or Ollama running locally with the configured `llama3` model

The first use downloads the embedding and reranker models. PDF extraction uses `pypdf`; scanned PDFs with no selectable text need OCR before upload. Resume matching sends resume text to Groq using the configured free-tier API key to extract search terms. The extracted profile is held in memory for matching and is not saved. Job results are ranked locally without an LLM call.

## Run locally on Windows

From the repository root in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `GROQ_API_KEY` to a free-tier key for Groq answer generation and resume extraction. Keep `.env` private and respect provider limits. If the key is absent, document Q&A can use Ollama at `http://localhost:11434` with model `llama3`; resume-based job discovery requires Groq.

Start the API in one terminal:

```powershell
cd app
python -m uvicorn api:app --reload --port 8000
```

Start the frontend in a second terminal:

```powershell
cd web
npm ci
npm run dev
```

Open the Vite URL printed in the frontend terminal (usually `http://localhost:5173`). The Vite proxy forwards `/api` requests to FastAPI on port 8000.

## Use the app

1. Open **Library** and upload a `.pdf`, `.md`, or `.txt` file.
2. Wait for indexing to finish. The original and index are saved by the configured backend: local disk in local mode, or Supabase Storage and PostgreSQL in Supabase mode.
3. Open **Ask** and ask a question about the document. Answers include citations linked to retrieved source chunks.
4. Use the pencil icon to rename a Library entry or the trash icon to delete the file and all indexed data for it.
5. In **Job matches**, upload a text-based `.pdf`, `.md`, or `.txt` resume and select **Find matching jobs**. The app extracts role and skill keywords, fetches recent remote listings from Jobicy, and ranks them locally. Follow each **View on Jobicy** link to see the listing and application instructions.

### Resume-based job discovery

The public [Jobicy API](https://github.com/Jobicy/remote-jobs-api/blob/main/README.md) needs no API key and returns remote listings. On a search, the app sends Jobicy only extracted role and skill keywords; it does not send the resume text, name, education, or full profile. Jobicy receives no request more than once per keyword set per hour from the running server; the cache is memory-only. Listings link to Jobicy and must retain that source attribution. The feed contains recently published jobs (seven-day window and a three-hour publication delay), not every open job. It is remote-only and does not guarantee listings specifically from Greenhouse or Lever.

The official Greenhouse and Lever APIs remain company-board feeds and do not provide a global all-company job search, so the app no longer asks users for their board tokens or slugs.

Summaries are optional and generated in the background when Groq is configured. Indexing and retrieval do not depend on summary generation.

The Library list loads when the app opens and stays mounted as you switch tabs, so returning to Library does not issue another list request. A browser refresh loads the list from the configured backend again.

## API routes

| Method | Route                        | Purpose                                                                    |
| ------ | ---------------------------- | -------------------------------------------------------------------------- |
| `POST` | `/api/ingest/upload`         | Save and index one supported document                                      |
| `POST` | `/api/query`                 | Retrieve relevant chunks and stream a cited answer                         |
| `POST` | `/api/career/resume/extract` | Parse a temporary resume upload and extract a structured profile with Groq |
| `POST` | `/api/career/jobs/discover`  | Search Jobicy using role/skill keywords and return locally ranked matches  |
| `GET`  | `/api/library/summaries`     | List saved Library entries                                                 |
| `POST` | `/api/library/rename`        | Rename a Library entry                                                     |
| `POST` | `/api/library/delete`        | Delete a document and its indexed data                                     |
| `GET`  | `/api/evals/results`         | Read evaluation result files                                               |

## Run retrieval evaluations

From the repository root:

```powershell
python evals/run_eval.py --isolated --label "demo-reranker-on"
python evals/run_eval.py --isolated --no-reranker --label "demo-reranker-off"
python evals/calibrate_abstention.py
python evals/faithfulness.py --questions 10
```

The retrieval evaluation uses `golden.json` and the same `retrieve()` function used by the API. `--isolated` creates a fresh temporary local index from `data/demo/` and removes it after the run; it does not write to your configured local indexes or Supabase project. Retrieval evaluations use local embeddings and reranking, so no API key is needed. A reranker-enabled run records per-question confidence scores; `calibrate_abstention.py` sweeps candidate thresholds on that run. Its result is in-sample and needs a separate held-out benchmark before use. After validation, configure a chosen value as `ABSTAIN_THRESHOLD` in `.env`. The no-reranker run does not report abstention metrics unless a threshold is explicitly passed. Faithfulness evaluation also needs a valid free-tier `GROQ_API_KEY`.

Run the separate synthetic job-ranking benchmark with `python evals/eval_job_matching.py`. It uses hand-authored relevance labels and the deterministic ranker; it makes no API calls. Treat its small fixture metrics as a development check, not evidence of real-world ranking quality.

The evaluation corpus in `data/demo/` is synthetic and contains no real personal information. The checked-in golden questions are designed for these documents.

## Docker

```powershell
docker build -t virtual-you .
docker run -p 8000:8000 --env-file .env virtual-you
```

The Docker image builds the frontend and serves it through FastAPI. The image does not contain your local `data/private/` uploads.

This project does not currently deploy to a hosted app. Build and run the Docker image on your own computer, or choose a host that supports Docker.

The Dockerfile copies and pre-ingests the synthetic corpus in `data/demo/`.

## Supabase persistence

Supabase mode keeps state outside the Docker container. Uploads go to a private Storage bucket; PostgreSQL stores document metadata, summaries, chunk text, and 384-dimensional embeddings. PostgreSQL full-text search and `pgvector` replace SQLite FTS5 and ChromaDB. The embedding and reranking models still run in the app container.

1. Create a Supabase project on the Free plan.
2. In **SQL Editor**, run [`supabase/schema.sql`](supabase/schema.sql). It is safe to rerun; it creates any missing Library tables, vector/full-text indexes, and a private `documents` bucket.
3. Copy the Project URL and a server-side Secret key (`sb_secret_...`) from **Settings → API Keys**. In **Connect**, copy the PostgreSQL Session Pooler URL (recommended if the host uses IPv4). Do not use the publishable/anon key.
4. Copy `.env.example` to `.env`, set `STORAGE_BACKEND=supabase`, and fill `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `SUPABASE_DB_URL`. The legacy `SUPABASE_SERVICE_ROLE_KEY` is also accepted.
5. For local Docker, pass `--env-file .env` as shown above. If you host the app elsewhere, configure these values as backend environment secrets on that host.
6. Upload a document in Library. It should appear after a refresh and after restarting/replacing the container.

To copy uploads already in the local Library, first configure the three Supabase connection values in `.env`, then run `python app/migrate_to_supabase.py` from the repository root. The script reads the existing local Library, uploads each saved original and rebuilds its search chunks in Supabase. It skips Library rows whose original upload is missing. After migration, set `STORAGE_BACKEND=supabase` for the app.

Supabase Free currently has 1 GB file storage and 500 MB database space; files are limited to 50 MB by the app and bucket. The free project can pause after a week of low activity. Free projects do not include automatic database backups, so export important documents and database data separately.

**Security:** the app has no user login. Resume extraction sends resume text to Groq; the temporary upload is deleted after parsing and the extracted profile is not persisted. Job search sends only role/skill keywords to Jobicy. The Supabase bucket is private and the server-side key stays in the backend, but the app's API routes are public wherever the app is publicly reachable. Use personal resumes only on a private/local instance until authentication and per-user data isolation are added. Never expose `SUPABASE_SECRET_KEY` or the legacy `SUPABASE_SERVICE_ROLE_KEY` in frontend code or a public repository.

## Evaluation history

The runs below were recorded before the current synthetic fixture corpus was restored. Two additional isolated runs on 2026-12-05 used a fixture version that explicitly said several unanswerable facts were absent; both scored 0.0 abstention accuracy and are also not a valid current baseline. That fixture conflict has been corrected. The dashboard marks those earlier isolated runs as using an old fixture. Rerun both configurations before treating any older number as a baseline for the current corpus.

| Date       | Label                  | recall@1 | recall@3 | recall@5 |    MRR | Notes                                                       |
| ---------- | ---------------------- | -------: | -------: | -------: | -----: | ----------------------------------------------------------- |
| 2026-12-02 | reranker=on (baseline) |   0.5111 |   0.9333 |   0.9556 | 1.0000 | Section-aware chunking, 400-token chunks, bge-small-en-v1.5 |
| 2026-12-02 | reranker=off           |   0.3778 |   0.3778 |   0.4889 | 0.8667 | Reranker improved recall@5 in this recorded run             |

## Project file guide

See [docs/FILE_GUIDE.md](docs/FILE_GUIDE.md) for a description of each project file and generated/local artifacts.
