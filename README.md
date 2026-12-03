# Virtual You

A private, searchable RAG application for asking questions about your documents. It combines semantic and keyword search, reranks retrieved passages, and generates cited answers in a React chat interface.

## How it works

```text
PDF / Markdown / text upload
  → persist original under data/private/library/
  → extract text, split into chunks, embed and index
      ├─ ChromaDB vectors in chroma_db/
      └─ SQLite FTS5 and metadata in fts.db

Question → BM25 + vector retrieval → reciprocal-rank fusion
         → cross-encoder reranking → Groq or Ollama answer with citations
```

Uploaded files and indexes are local to the machine running the API. User uploads are stored under `data/private/`, which is ignored by Git. Deleting a Library entry removes its saved upload, Library record, summary cache entry, and matching search-index chunks.

## Requirements

- Python 3.11 or newer
- Node.js 22 or newer and npm
- A Groq API key, or Ollama running locally with the configured `llama3` model

The first use downloads the embedding and reranker models. PDF extraction uses `pypdf`; scanned PDFs with no selectable text need OCR before upload.

## Run locally on Windows

From the repository root in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `GROQ_API_KEY` to a valid key if you want Groq generation. Keep `.env` private. If the key is absent, generation uses Ollama at `http://localhost:11434` with model `llama3`.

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
2. Wait for indexing to finish. The original is stored locally, and the Library record remains available after tab changes or API restarts.
3. Open **Ask** and ask a question about the document. Answers include citations linked to retrieved source chunks.
4. Use the pencil icon to rename a Library entry or the trash icon to delete the file and all indexed data for it.

Summaries are optional and generated in the background when Groq is configured. Indexing and retrieval do not depend on summary generation.

## API routes

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/api/ingest/upload` | Save and index one supported document |
| `POST` | `/api/query` | Retrieve relevant chunks and stream a cited answer |
| `GET` | `/api/library/summaries` | List saved Library entries |
| `POST` | `/api/library/rename` | Rename a Library entry |
| `POST` | `/api/library/delete` | Delete a document and its indexed data |
| `GET` | `/api/evals/results` | Read evaluation result files |

## Run retrieval evaluations

From the repository root:

```powershell
cd evals
python run_eval.py
python run_eval.py --no-reranker --label "reranker=off"
python faithfulness.py --questions 10
```

The retrieval evaluation uses `golden.json` and the same `retrieve()` function used by the API. Faithfulness evaluation also needs a valid `GROQ_API_KEY`.

**Corpus note:** `golden.json` refers to the synthetic Alex documents. Those files are currently absent from this working tree, so restore the demo documents or update the golden set before expecting the checked-in evaluation questions to run against that corpus.

## Docker

```powershell
docker build -t virtual-you .
docker run -p 8000:8000 -e GROQ_API_KEY=your_key virtual-you
```

The Docker image builds the frontend and serves it through FastAPI. The image does not contain your local `data/private/` uploads.

The Dockerfile copies and pre-ingests `data/demo/`. That corpus is empty in this working tree, and its original files are deleted here; restore the demo files or adjust the Dockerfile before building from a clean checkout.

## Evaluation history

| Date | Label | recall@1 | recall@3 | recall@5 | MRR | Notes |
|---|---|---:|---:|---:|---:|---|
| 2026-12-02 | reranker=on (baseline) | 0.5111 | 0.9333 | 0.9556 | 1.0000 | Section-aware chunking, 400-token chunks, bge-small-en-v1.5 |
| 2026-12-02 | reranker=off | 0.3778 | 0.3778 | 0.4889 | 0.8667 | Reranker improved recall@5 in this recorded run |

## Project file guide

See [docs/FILE_GUIDE.md](docs/FILE_GUIDE.md) for a description of each project file and generated/local artifacts.
