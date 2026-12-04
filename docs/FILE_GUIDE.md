# Virtual You: File Guide

This guide describes the project files currently present in the working tree. It excludes installed dependencies, secrets, and generated local databases. Paths are relative to the repository root.

## Root files

| File | Purpose |
|---|---|
| `.dockerignore` | Excludes local databases, private files, environment files, documentation, and development artifacts from Docker build context. |
| `.env.example` | Template for local configuration, including backend selection, Supabase connection settings, Groq, and Hugging Face deployment values. Copy it to `.env`; do not commit real secrets. |
| `.gitignore` | Keeps Python/Node build artifacts, private uploads, local indexes, and environment files out of version control. |
| `Dockerfile` | Builds the Vite frontend, installs the Python backend, copies and pre-ingests `data/demo/`, and serves the app through Uvicorn. The demo directory must be present in the build context. |
| `README.md` | Main project overview, local setup, usage, API routes, evaluation instructions, and links to this guide. |
| `README_HF.md` | Hugging Face Spaces metadata that configures the project to use the Docker SDK on port 8000. |
| `requirements.txt` | Python dependencies for FastAPI, document parsing, embeddings, ChromaDB, Groq, and evaluation. |
| `supabase/schema.sql` | Supabase schema for the Library, summaries, chunk text, pgvector embeddings, full-text index, and private upload bucket. |

## Backend: `app/`

| File | Purpose |
|---|---|
| `app/api.py` | FastAPI routes for uploads, queries, Library listing/rename/delete, evaluation results, and production frontend serving. Uploads go to local disk or Supabase Storage; summaries run as background tasks. |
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
| `web/src/components/Sidebar.tsx` | Navigation for Ask, Library, and Evals, plus the demo-mode badge. |
| `web/src/components/SourcePanel.tsx` | Displays retrieved source chunks, scores, and citation selection state. |
| `web/src/lib/api.ts` | Browser API client for streaming queries, uploads, Library operations, and evaluation results. |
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
| `evals/run_eval.py` | Runs retrieval metrics (recall@k, MRR, abstention accuracy) and writes a timestamped JSON result. |
| `evals/results/20261202T085517.json` | Recorded evaluation run. |
| `evals/results/20261202T085648.json` | Recorded evaluation run. |
| `evals/results/20261202T090046.json` | Recorded evaluation run. |
| `evals/results/20261202T090354.json` | Recorded evaluation run. |

The dashboard reads result JSON files from `evals/results/`. New results are created by the evaluation scripts.

## CI/CD: `.github/workflows/`

| File | Purpose |
|---|---|
| `.github/workflows/deploy.yml` | Builds and publishes the Docker image to GHCR, then syncs the app to Hugging Face Spaces. |
| `.github/workflows/eval-nightly.yml` | Runs scheduled/manual faithfulness evaluation and archives its result artifact. |
| `.github/workflows/eval-pr.yml` | Runs retrieval evaluations on pull requests and enforces a recall@5 gate. |

## Project notes: `docs/`

| File | Purpose |
|---|---|
| `docs/docker_fixes.md` | Historical notes on Docker build and deployment fixes. |
| `docs/final_plan.txt` | Original project plan, architecture, milestones, and completion checklist. |
| `docs/further_scope.txt` | Proposed post-v1 feature ideas and priorities. |
| `docs/FILE_GUIDE.md` | This file: descriptions of project files and local artifacts. |

## Data and local runtime artifacts

| Path | Purpose |
|---|---|
| `data/demo/` | Optional synthetic documents for the sample corpus. This directory is empty in the current working tree. |
| `data/private/` | Git-ignored location for uploaded originals when `STORAGE_BACKEND=local`. |
| `chroma_db/` | Generated local vector index when `STORAGE_BACKEND=local`; Supabase mode uses PostgreSQL pgvector instead. |
| `fts.db` | Generated local SQLite database for FTS5 keyword search, chunk metadata, Library entries, and cached summaries; Supabase mode uses PostgreSQL instead. |
| `.env` | Local secrets/configuration file. It is intentionally excluded from this guide and should remain untracked. |
| `web/node_modules/` | Installed npm dependencies; generated by `npm ci` and not part of the source documentation. |

The original demo documents below are tracked by Git but deleted in the current working tree. The golden evaluation set still expects their document IDs.

| Missing file | Intended content |
|---|---|
| `data/demo/alex_resume_v1.md` | Synthetic first-version resume for Alex Rivera; baseline work history, education, skills, and projects. |
| `data/demo/alex_resume_v2.md` | Synthetic later resume version; includes changed role details and newer projects for version-difference questions. |
| `data/demo/movielens_readme.md` | Synthetic MovieLens recommender project description, including approach, data, evaluation metrics, and results. |
