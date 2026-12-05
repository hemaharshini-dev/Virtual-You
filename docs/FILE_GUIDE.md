# Virtual You: File Guide

This guide describes the project files currently present in the working tree. It excludes installed dependencies, secrets, and generated local databases. Paths are relative to the repository root.

## Root files

| File | Purpose |
|---|---|
| `.dockerignore` | Excludes local databases, private files, environment files, documentation, and development artifacts from Docker build context. |
| `.env.example` | Template for local configuration, including backend selection, Supabase connection settings, and Groq. Copy it to `.env`; do not commit real secrets. |
| `.gitignore` | Keeps Python/Node build artifacts, private uploads, local indexes, and environment files out of version control. |
| `Dockerfile` | Builds the Vite frontend, installs the Python backend, copies and pre-ingests `data/demo/`, and serves the app through Uvicorn. The demo directory must be present in the build context. |
| `README.md` | Main project overview, local setup, usage, API routes, evaluation instructions, and links to this guide. |
| `requirements.txt` | Python dependencies for FastAPI, document parsing, embeddings, ChromaDB, Groq, and evaluation. |
| `supabase/schema.sql` | Supabase schema for Library files, summaries, chunks, pgvector embeddings, full-text index, and private upload bucket. Rerun safely after schema updates. |

## Backend: `app/`

| File | Purpose |
|---|---|
| `app/api.py` | FastAPI routes for uploads, queries, Library listing/rename/delete, evaluation results, and production frontend serving. Uploads go to local disk or Supabase Storage; summaries run as background tasks. |
| `app/resume_profile.py` | Temporary resume search-term schema and Groq extraction; extracted data is not persisted. |
| `app/career_jobs.py` | Transient job posting validation and deterministic profile-to-job ranking. |
| `app/job_sources.py` | Keyless Jobicy remote-jobs API client, one-hour in-memory cache, and local skill-keyword detection. |
| `app/generate.py` | Builds the grounded answer prompt and streams completions from Groq or Ollama. It also handles low-confidence abstentions. |
| `app/ingest.py` | Parses Markdown, PDF, and text; chunks documents; writes vectors and keyword/metadata data to either local ChromaDB/SQLite or Supabase PostgreSQL; tracks Library entries and handles deletion. |
| `app/persistence.py` | Chooses local or Supabase persistence and provides PostgreSQL and private Storage connections. |
| `app/migrate_to_supabase.py` | Copies saved local Library files and rebuilds their indexes in a configured Supabase project. |
| `app/retrieve.py` | Performs BM25 and vector retrieval, reciprocal-rank fusion, cross-encoder reranking, and low-confidence detection. Shared by the API and evaluation harness. |

## Frontend: `web/`

| File | Purpose |
|---|---|
| `web/.gitignore` | Ignores frontend dependencies, build output, and local environment files. |
| `web/.oxlintrc.json` | Oxlint configuration and enabled React/TypeScript rule sets. |
| `web/README.md` | Vite starter-template notes; `README.md` at the repository root is the application guide. |
| `web/index.html` | Vite HTML entry point and root element for the React app. |
| `web/package.json` | Frontend scripts and direct npm dependencies. |
| `web/package-lock.json` | Exact npm dependency resolution used by `npm ci` and the Docker frontend build. |
| `web/tsconfig.json` | TypeScript project references for the application and Vite configuration. |
| `web/tsconfig.app.json` | TypeScript compiler settings for React application source. |
| `web/tsconfig.node.json` | TypeScript compiler settings for Node-based Vite configuration. |
| `web/vite.config.ts` | Vite, React, Tailwind, `@` import alias, and development proxy to the FastAPI `/api` routes. |
| `web/public/favicon.svg` | Browser tab icon. |
| `web/public/icons.svg` | Public SVG icon resource. |
| `web/src/App.tsx` | Top-level app shell and page selection between Ask, Library, and Evals. Library stays mounted across tab switches to retain its loaded list and avoid repeat requests. |
| `web/src/main.tsx` | React entry point; mounts `App` and global CSS. |
| `web/src/index.css` | Tailwind import and shared colors, typography, radii, and scrollbar styles. |
| `web/src/assets/hero.png` | Local image asset available to the frontend. |
| `web/src/components/Button.tsx` | Reusable styled button component with variants and sizes. |
| `web/src/components/CitationChip.tsx` | Clickable citation marker rendered inline in an answer. |
| `web/src/components/Sidebar.tsx` | Navigation for Ask, Library, Job Matches, and Evals, plus the demo-mode badge. |
| `web/src/components/SourcePanel.tsx` | Displays retrieved source chunks, scores, and citation selection state. |
| `web/src/lib/api.ts` | Browser API client for streaming queries, uploads, Library operations, and evaluation results. |
| `web/src/lib/jobDiscovery.ts` | Temporary resume profile/job types and resume extraction/job discovery API client. |
| `web/src/pages/JobMatches.tsx` | Resume upload, Jobicy discovery, and profile-based ranked job cards. |
| `web/src/lib/types.ts` | TypeScript data contracts for chat messages, sources, documents, and evaluation results. |
| `web/src/lib/utils.ts` | Shared class-name merging helper built on `clsx` and `tailwind-merge`. |
| `web/src/pages/Ask.tsx` | Chat interface, query submission, streamed answer display, citation links, and source panel. |
| `web/src/pages/EvalDashboard.tsx` | Evaluation history chart, metric table, and per-question failure display. |
| `web/src/pages/Library.tsx` | Scrollable document library with upload, rename, delete, and one-time initial list loading. |

## Evaluation: `evals/`

| File | Purpose |
|---|---|
| `evals/faithfulness.py` | Generates answers for selected questions, splits them into claims, judges support with Groq, and caches verdicts. |
| `evals/golden.json` | Retrieval evaluation questions, expected document IDs, and unanswerable cases. |
| `evals/run_eval.py` | Runs retrieval metrics (recall@k, MRR, abstention accuracy); `--isolated` evaluates against a temporary synthetic-only local index. |
| `evals/calibrate_abstention.py` | Sweeps reranker thresholds from confidence scores in a labeled retrieval run; reports in-sample balanced accuracy. |
| `evals/eval_job_matching.py` | Runs a no-API resume/job ranking benchmark against `job_match_golden.json`. |
| `evals/job_match_golden.json` | Synthetic profiles, job postings, and graded relevance labels for job-match evaluation. |
| `evals/results/20261202T085517.json` | Recorded evaluation run. |
| `evals/results/20261202T085648.json` | Recorded evaluation run. |
| `evals/results/20261202T090046.json` | Recorded evaluation run. |
| `evals/results/20261202T090354.json` | Recorded evaluation run. |

The dashboard reads result JSON files from `evals/results/`. New results are created by the evaluation scripts.

## GitHub Actions

There are currently no workflow files configured in `.github/workflows/`; evaluations can be run locally using the scripts under `evals/`.

## Project notes: `docs/`

| File | Purpose |
|---|---|
| `docs/docker_fixes.md` | Historical notes on Docker build and deployment fixes. |
| `docs/DEMO_SCRIPT.md` | Short spoken demo walkthrough and résumé-ready project entry. |
| `docs/JOB_DISCOVERY.md` | Resume-based job discovery architecture, privacy behavior, and Jobicy feed limitations. |
| `docs/final_plan.txt` | Original project plan, architecture, milestones, and completion checklist. |
| `docs/further_scope.txt` | Proposed post-v1 feature ideas and priorities. |
| `docs/FILE_GUIDE.md` | This file: descriptions of project files and local artifacts. |

## Data and local runtime artifacts

| Path | Purpose |
|---|---|
| `data/demo/` | Synthetic sample corpus used by the isolated retrieval evaluation and Docker demo. It currently contains both Alex resume versions and the MovieLens recommender project README. |
| `data/private/` | Git-ignored location for uploaded originals when `STORAGE_BACKEND=local`. |
| `chroma_db/` | Generated local vector index when `STORAGE_BACKEND=local`; Supabase mode uses PostgreSQL pgvector instead. |
| `fts.db` | Generated local SQLite database for FTS5 keyword search, chunk metadata, Library entries, and cached summaries; Supabase mode uses PostgreSQL instead. |
| `.env` | Local secrets/configuration file. It is intentionally excluded from this guide and should remain untracked. |
| `web/node_modules/` | Installed npm dependencies; generated by `npm ci` and not part of the source documentation. |

The retrieval evaluation's `golden.json` questions refer to these synthetic documents by their document IDs. `python evals/run_eval.py --isolated` builds a temporary index from the files in `data/demo/` and leaves the configured local or Supabase index untouched.
