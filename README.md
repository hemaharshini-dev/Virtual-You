# Virtual You

A private, searchable RAG system over your professional docs — hybrid retrieval, CI-gated evals, and a beautiful React UI.

## Architecture

```
Docs (PDF / Markdown)
  └─ ingest.py
       ├─ section-aware chunker  (metadata: doc_id, section, version, date)
       ├─ ChromaDB               (vector index, cosine similarity)
       └─ SQLite FTS5            (BM25 keyword index)

Query
  └─ retrieve.py
       ├─ BM25 search    (SQLite FTS5)
       ├─ Vector search  (ChromaDB + bge-small-en-v1.5)
       ├─ RRF fusion
       └─ Cross-encoder reranker  (ms-marco-MiniLM-L-6-v2)

Top-k chunks
  └─ generate.py
       ├─ Forced [1][2] citations
       ├─ Abstention when low confidence
       └─ Groq (demo) / Ollama (local)

FastAPI → React UI
```

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.11, FastAPI |
| Embeddings | bge-small-en-v1.5 |
| Vector store | ChromaDB (persistent) |
| Keyword search | SQLite FTS5 (BM25) |
| Reranker | cross-encoder/ms-marco-MiniLM-L-6-v2 |
| LLM | Ollama (local) / Groq free tier (demo) |
| Frontend | React, Vite, TypeScript, Tailwind, shadcn/ui |
| CI/CD | GitHub Actions, GHCR, HF Spaces |

## Quick Start

```bash
# 1. Clone and set up Python env
git clone https://github.com/your-username/virtual-you
cd virtual-you
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Set env vars
cp .env.example .env
# edit .env with your GROQ_API_KEY

# 3. Ingest demo corpus
cd app && python ingest.py ../data/demo

# 4. Test retrieval
python retrieve.py "What ML projects has Alex worked on?"

# 5. Start API
python api.py

# 6. Start frontend (separate terminal)
cd web && npm install && npm run dev
```

## Running Evals

```bash
# Retrieval eval (recall@1/3/5, MRR, abstention)
cd evals && python run_eval.py

# With reranker off (for ablation)
python run_eval.py --no-reranker --label "reranker=off"

# Faithfulness eval (requires GROQ_API_KEY)
python faithfulness.py --questions 10
```

## Experiment Log

| Date | Label | recall@1 | recall@3 | recall@5 | MRR | Notes |
|------|-------|----------|----------|----------|-----|-------|
| 2026-12-02 | reranker=on (baseline) | 0.5111 | 0.9333 | 0.9556 | 1.0000 | Section-aware chunking, 400 tok chunks, bge-small-en-v1.5 |
| 2026-12-02 | reranker=off | 0.3778 | 0.3778 | 0.4889 | 0.8667 | Reranker adds +0.47 recall@5. Version-diff questions fail without it. |

## Docker

```bash
docker build -t virtual-you .
docker run -p 8000:8000 -e GROQ_API_KEY=your_key virtual-you
```

## Project Structure

```
virtual-you/
├── app/
│   ├── ingest.py       # parse → chunk → ChromaDB + FTS5
│   ├── retrieve.py     # BM25 + vector + RRF + reranker
│   ├── generate.py     # prompt builder, Groq/Ollama adapter
│   └── api.py          # FastAPI routes
├── web/                # React frontend (Weekend 4)
├── data/
│   ├── demo/           # synthetic persona docs (committed)
│   └── private/        # your real docs (gitignored)
├── evals/
│   ├── golden.json     # 20 questions + expected sources
│   ├── run_eval.py     # retrieval eval harness
│   ├── faithfulness.py # claim-level faithfulness judge
│   └── results/        # one JSON per run
├── .github/workflows/
│   ├── eval-pr.yml     # retrieval evals on every PR
│   ├── eval-nightly.yml
│   └── deploy.yml
├── Dockerfile
└── README.md
```

## Definition of Done

- [ ] Public HF Spaces URL + public GitHub repo
- [ ] README experiment log with actual numbers
- [ ] Eval Dashboard showing recall@k history
- [ ] CI failure screenshot (bad chunking change failing recall@5 gate)
- [ ] Judge-vs-human agreement number
- [ ] 5 real queries + what you learned
