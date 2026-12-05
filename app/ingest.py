"""
ingest.py — parse docs → section-aware chunks → ChromaDB (vectors) + SQLite FTS5 (BM25)
           + per-doc summary generation (cached in SQLite, generated once via Groq)

Supported formats: .md / .markdown, .pdf, .txt
Flow:
  parse_doc() → chunk_doc() → index_chunks() → get_or_create_summary()
  ingest_file() and ingest_directory() are the public entry points.
"""

import os
import re
import sqlite3
import hashlib
from pathlib import Path
from typing import Optional

import frontmatter
import pypdf
import chromadb
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from persistence import using_supabase, get_pg_conn, delete_object

# Load .env so GROQ_API_KEY is available for summary generation
load_dotenv(Path(__file__).parent.parent / ".env")

# ── config ───────────────────────────────────────────────────────────────────
CHROMA_PATH = Path(os.environ.get("VIRTUAL_YOU_CHROMA_PATH", Path(__file__).parent.parent / "chroma_db"))
SQLITE_PATH = Path(os.environ.get("VIRTUAL_YOU_SQLITE_PATH", Path(__file__).parent.parent / "fts.db"))
LIBRARY_FILES_PATH = Path(__file__).parent.parent / "data" / "private" / "library"

# bge-small-en-v1.5: 33M params, 512-dim, fast on CPU, strong for retrieval
EMBED_MODEL = "BAAI/bge-small-en-v1.5"

# 400 tokens keeps chunks small enough for precise retrieval but large enough
# to carry full context. Tune this in Weekend 2 experiments.
CHUNK_SIZE = 400
CHUNK_OVERLAP = 80   # ~20% overlap so sentences don't get cut at boundaries

# How much of the raw text to send to the LLM for summarisation.
# Keeps prompt size reasonable even for large docs.
SUMMARY_MAX_CHARS = 6000


# ── singleton models ─────────────────────────────────────────────────────────
# Load once per process — embedding models are expensive to initialise.

_embedder: Optional[SentenceTransformer] = None
_chroma_collection = None


def get_embedder() -> SentenceTransformer:
    global _embedder
    if _embedder is None:
        _embedder = SentenceTransformer(EMBED_MODEL)
    return _embedder


def get_collection():
    """
    Returns the persistent ChromaDB collection.
    cosine space: normalised dot product — works well with bge embeddings
    which are trained with cosine similarity in mind.
    """
    if using_supabase():
        raise RuntimeError("ChromaDB is only used when STORAGE_BACKEND=local.")
    global _chroma_collection
    if _chroma_collection is None:
        client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        _chroma_collection = client.get_or_create_collection(
            name="virtual_you",
            metadata={"hnsw:space": "cosine"},
        )
    return _chroma_collection


# ── SQLite setup ─────────────────────────────────────────────────────────────

def get_fts_conn() -> sqlite3.Connection:
    """
    Opens (or creates) the SQLite DB with three tables:
    - chunks_fts:   virtual FTS5 table for BM25 keyword search
    - chunks_meta:  full chunk data for retrieval result assembly
    - doc_summaries: cached per-doc summaries — generated once, reused forever

    The doc_summaries table is keyed by a content hash of the raw text,
    so if the file changes, the summary is regenerated automatically.
    """
    if using_supabase():
        raise RuntimeError("SQLite is only used when STORAGE_BACKEND=local.")
    conn = sqlite3.connect(str(SQLITE_PATH))
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts
        USING fts5(chunk_id, text, doc_id, section, tokenize='porter ascii')
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS chunks_meta (
            chunk_id TEXT PRIMARY KEY,
            doc_id   TEXT,
            doc_type TEXT,
            version  INTEGER,
            date     TEXT,
            person   TEXT,
            section  TEXT,
            text     TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS doc_summaries (
            content_hash TEXT PRIMARY KEY,
            doc_id       TEXT,
            filename     TEXT,
            summary      TEXT,
            created_at   TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS library_docs (
            doc_id     TEXT PRIMARY KEY,
            filename   TEXT NOT NULL,
            summary    TEXT NOT NULL DEFAULT '',
            stored_name TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    library_columns = {row[1] for row in conn.execute("PRAGMA table_info(library_docs)")}
    if "stored_name" not in library_columns:
        conn.execute("ALTER TABLE library_docs ADD COLUMN stored_name TEXT")
    conn.commit()
    return conn


# ── parsing ──────────────────────────────────────────────────────────────────

def parse_markdown(path: Path) -> tuple[dict, str]:
    """
    python-frontmatter splits YAML front matter from the body.
    Front matter carries doc_id, version, date, person — used as chunk metadata.
    """
    post = frontmatter.load(str(path))
    return dict(post.metadata), post.content


def parse_pdf(path: Path) -> tuple[dict, str]:
    """
    pypdf extracts text page by page. No front matter in PDFs,
    so we synthesise metadata from the filename.
    """
    reader = pypdf.PdfReader(str(path))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    return {
        "doc_id":   path.stem,
        "doc_type": "pdf",
        "version":  1,
        "date":     "",
        "person":   "",
    }, text


def parse_txt(path: Path) -> tuple[dict, str]:
    """
    Plain text files — read as UTF-8, fall back to latin-1 if needed.
    Metadata is synthesised from the filename, same as PDFs.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_text(encoding="latin-1")
    return {
        "doc_id":   path.stem,
        "doc_type": "txt",
        "version":  1,
        "date":     "",
        "person":   "",
    }, text


def parse_doc(path: Path) -> tuple[dict, str]:
    """Dispatch to the right parser based on file extension."""
    if path.suffix in {".md", ".markdown"}:
        return parse_markdown(path)
    if path.suffix == ".pdf":
        return parse_pdf(path)
    if path.suffix == ".txt":
        return parse_txt(path)
    raise ValueError(f"Unsupported file type: {path.suffix}")


# ── summary generation + caching ─────────────────────────────────────────────

def _content_hash(text: str) -> str:
    """MD5 of the raw text — used as the cache key for summaries."""
    return hashlib.md5(text.encode()).hexdigest()


def _generate_summary_via_groq(doc_id: str, text: str) -> str:
    """
    Call Groq to generate a 3-5 sentence summary of the document.
    Only called on first ingest or when the file content changes.
    Truncates input to SUMMARY_MAX_CHARS to stay within token limits.
    """
    from groq import Groq
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    truncated = text[:SUMMARY_MAX_CHARS]
    resp = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a document summariser. "
                    "Write a concise 3-5 sentence summary of the document. "
                    "Focus on: what type of document it is, who it's about, "
                    "key skills/experience/projects mentioned, and time period covered. "
                    "Be factual and specific."
                ),
            },
            {"role": "user", "content": f"Document ({doc_id}):\n\n{truncated}"},
        ],
        temperature=0.1,
        max_tokens=200,
    )
    return resp.choices[0].message.content.strip()


def get_or_create_summary(doc_id: str, filename: str, text: str) -> str:
    """
    Returns the cached summary for this document if it exists,
    otherwise generates one via Groq, stores it, and returns it.

    Cache key is the MD5 of the raw text — so if the file is updated,
    the old summary is replaced with a fresh one automatically.

    Falls back gracefully if GROQ_API_KEY is not set (returns empty string).
    """
    content_hash = _content_hash(text)

    if using_supabase():
        conn = get_pg_conn()
        row = conn.execute("SELECT summary FROM public.doc_summaries WHERE content_hash=%s", (content_hash,)).fetchone()
        if row:
            conn.close()
            return row["summary"]
        if not os.environ.get("GROQ_API_KEY"):
            conn.close()
            return ""
        summary = _generate_summary_via_groq(doc_id, text)
        conn.execute(
            "INSERT INTO public.doc_summaries(content_hash,doc_id,filename,summary) VALUES (%s,%s,%s,%s) "
            "ON CONFLICT(content_hash) DO UPDATE SET doc_id=excluded.doc_id,filename=excluded.filename,summary=excluded.summary",
            (content_hash, doc_id, filename, summary),
        )
        conn.commit()
        conn.close()
        return summary

    conn = get_fts_conn()

    # Check cache first — avoid calling the LLM on every ingest run
    row = conn.execute(
        "SELECT summary FROM doc_summaries WHERE content_hash = ?",
        (content_hash,)
    ).fetchone()

    if row:
        conn.close()
        return row[0]

    # Not cached — generate and store
    if not os.environ.get("GROQ_API_KEY"):
        conn.close()
        return ""   # Summary skipped — no API key available

    summary = _generate_summary_via_groq(doc_id, text)
    conn.execute(
        "INSERT OR REPLACE INTO doc_summaries(content_hash, doc_id, filename, summary) VALUES (?,?,?,?)",
        (content_hash, doc_id, filename, summary),
    )
    conn.commit()
    conn.close()
    return summary


def get_all_summaries() -> list[dict]:
    """Return indexed documents, whether or not an LLM summary is available."""
    if using_supabase():
        conn = get_pg_conn()
        rows = conn.execute(
            "SELECT doc_id,filename,summary,created_at FROM public.library_docs ORDER BY created_at DESC"
        ).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    conn = get_fts_conn()
    # Backfill documents indexed before library_docs existed (or ingested without a key).
    conn.execute("""
        INSERT OR IGNORE INTO library_docs(doc_id, filename, summary)
        SELECT doc_id, doc_id, '' FROM chunks_meta GROUP BY doc_id
    """)
    conn.execute("""
        INSERT OR IGNORE INTO library_docs(doc_id, filename, summary, created_at)
        SELECT doc_id, filename, summary, created_at FROM doc_summaries
    """)
    rows = conn.execute(
        "SELECT doc_id, filename, summary, created_at FROM library_docs ORDER BY created_at DESC"
    ).fetchall()
    conn.close()
    return [
        {"doc_id": r[0], "filename": r[1], "summary": r[2], "created_at": r[3]}
        for r in rows
    ]


def generate_and_save_summary(
    doc_id: str,
    filename: str,
    text: str,
    stored_name: str | None = None,
) -> None:
    """Generate the optional summary after upload and save it to the library row."""
    try:
        if using_supabase():
            conn = get_pg_conn()
            current = conn.execute("SELECT stored_name FROM public.library_docs WHERE doc_id=%s", (doc_id,)).fetchone()
            conn.close()
            if not current or (stored_name and current["stored_name"] != stored_name):
                return
            summary = get_or_create_summary(doc_id, filename, text)
            if not summary:
                return
            conn = get_pg_conn()
            if stored_name:
                conn.execute(
                    "UPDATE public.library_docs SET summary=%s WHERE doc_id=%s AND stored_name=%s",
                    (summary, doc_id, stored_name),
                )
            else:
                conn.execute("UPDATE public.library_docs SET summary=%s WHERE doc_id=%s", (summary, doc_id))
            conn.commit()
            conn.close()
            return

        conn = get_fts_conn()
        current = conn.execute(
            "SELECT stored_name FROM library_docs WHERE doc_id=?", (doc_id,)
        ).fetchone()
        conn.close()
        if not current or (stored_name and current[0] != stored_name):
            return

        summary = get_or_create_summary(doc_id, filename, text)
        if not summary:
            return
        conn = get_fts_conn()
        current = conn.execute(
            "SELECT stored_name FROM library_docs WHERE doc_id=?", (doc_id,)
        ).fetchone()
        if not current or (stored_name and current[0] != stored_name):
            conn.execute(
                "DELETE FROM doc_summaries WHERE doc_id=? AND content_hash=?",
                (doc_id, _content_hash(text)),
            )
            conn.commit()
            conn.close()
            return
        conn.execute(
            "UPDATE library_docs SET summary=? WHERE doc_id=?",
            (summary, doc_id),
        )
        conn.commit()
        conn.close()
    except Exception as exc:
        # Indexing already succeeded; a summary provider failure should not undo it.
        print(f"  [warning] summary generation failed for {filename}: {exc}")


def delete_document(doc_id: str) -> bool:
    """Delete a document's saved upload, library row, summaries, and search chunks."""
    if using_supabase():
        conn = get_pg_conn()
        row = conn.execute("SELECT stored_name FROM public.library_docs WHERE doc_id=%s", (doc_id,)).fetchone()
        conn.execute("DELETE FROM public.library_docs WHERE doc_id=%s", (doc_id,))
        conn.execute("DELETE FROM public.doc_summaries WHERE doc_id=%s", (doc_id,))
        conn.commit()
        conn.close()
        if row:
            delete_object(row["stored_name"])
        return row is not None

    conn = get_fts_conn()
    row = conn.execute(
        "SELECT stored_name FROM library_docs WHERE doc_id=?", (doc_id,)
    ).fetchone()

    # Chroma metadata filtering also removes stale vector chunks that may not
    # have a corresponding SQLite metadata row.
    get_collection().delete(where={"doc_id": doc_id})
    conn.execute("DELETE FROM chunks_fts WHERE doc_id=?", (doc_id,))
    conn.execute("DELETE FROM chunks_meta WHERE doc_id=?", (doc_id,))
    conn.execute("DELETE FROM doc_summaries WHERE doc_id=?", (doc_id,))
    conn.execute("DELETE FROM library_docs WHERE doc_id=?", (doc_id,))
    conn.commit()
    conn.close()

    library_root = LIBRARY_FILES_PATH.resolve()
    stored_names = [row[0]] if row and row[0] else [f"{doc_id}{suffix}" for suffix in (".pdf", ".md", ".txt")]
    for stored_name in stored_names:
        stored_file = (library_root / stored_name).resolve()
        if stored_file.parent == library_root:
            stored_file.unlink(missing_ok=True)
    return row is not None


# ── section-aware chunking ───────────────────────────────────────────────────

def _split_into_sections(text: str) -> list[tuple[str, str]]:
    """
    Split markdown body into (heading, body) pairs using H1/H2/H3 headings.

    Why section-aware instead of pure sliding window?
    A chunk that crosses a section boundary (e.g. half Experience, half Education)
    confuses the retriever — the embedding averages two unrelated topics.
    Keeping chunks within sections improves precision.

    Falls back to a single 'document' section for plain text / PDFs with no headings.
    """
    pattern = re.compile(r"^(#{1,3} .+)$", re.MULTILINE)
    matches = list(pattern.finditer(text))

    if not matches:
        return [("document", text.strip())]

    sections = []
    for i, match in enumerate(matches):
        heading = match.group(1).lstrip("#").strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            sections.append((heading, body))
    return sections


def _sliding_chunks(text: str, size: int, overlap: int) -> list[str]:
    """
    Sliding window over character-level text.
    size and overlap are in approximate tokens; multiply by 4 to get chars.
    Overlap ensures sentences split at a boundary still appear fully in one chunk.
    """
    char_size = size * 4
    char_overlap = overlap * 4
    chunks, start = [], 0
    while start < len(text):
        end = min(start + char_size, len(text))
        chunks.append(text[start:end].strip())
        if end == len(text):
            break
        start += char_size - char_overlap
    return [c for c in chunks if c]


def chunk_doc(meta: dict, text: str) -> list[dict]:
    """
    Two-level chunking:
    1. Split into sections by markdown heading (falls back to single section for txt/pdf)
    2. Within each section, apply sliding window if the section is long

    Stable MD5 IDs mean re-ingesting the same doc is idempotent (upsert, not duplicate).
    """
    sections = _split_into_sections(text)
    chunks = []

    for section_heading, section_text in sections:
        sub_chunks = _sliding_chunks(section_text, CHUNK_SIZE, CHUNK_OVERLAP)

        for i, chunk_text in enumerate(sub_chunks):
            chunk_id = hashlib.md5(
                f"{meta.get('doc_id', '')}::{section_heading}::{i}::{chunk_text[:40]}".encode()
            ).hexdigest()

            chunks.append({
                "chunk_id": chunk_id,
                "doc_id":   meta.get("doc_id", "unknown"),
                "doc_type": meta.get("doc_type", "unknown"),
                "version":  int(meta.get("version", 1)),
                "date":     str(meta.get("date", "")),
                "person":   meta.get("person", ""),
                "section":  section_heading,
                "text":     chunk_text,
            })
    return chunks


# ── indexing ─────────────────────────────────────────────────────────────────

def index_chunks(chunks: list[dict]) -> None:
    """
    Write chunks to both indexes in one pass:
    - ChromaDB: embeddings + metadata for vector search
    - SQLite FTS5: text for BM25 keyword search

    Upsert (INSERT OR REPLACE) makes re-ingestion idempotent.
    Batch-encode all texts at once — much faster than one-by-one.
    """
    if not chunks:
        return

    embedder = get_embedder()

    texts = [c["text"] for c in chunks]
    # normalize_embeddings=True required for cosine similarity to work correctly
    embeddings = embedder.encode(texts, normalize_embeddings=True).tolist()

    if using_supabase():
        from pgvector import Vector

        conn = get_pg_conn()
        doc_ids = {c["doc_id"] for c in chunks}
        for doc_id in doc_ids:
            conn.execute(
                "INSERT INTO public.library_docs(doc_id,filename) VALUES (%s,%s) ON CONFLICT(doc_id) DO NOTHING",
                (doc_id, doc_id),
            )
        for chunk, embedding in zip(chunks, embeddings):
            conn.execute(
                """INSERT INTO public.chunks
                   (chunk_id,doc_id,doc_type,version,date,person,section,text,embedding)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT(chunk_id) DO UPDATE SET doc_id=excluded.doc_id,doc_type=excluded.doc_type,
                   version=excluded.version,date=excluded.date,person=excluded.person,section=excluded.section,
                   text=excluded.text,embedding=excluded.embedding""",
                (chunk["chunk_id"], chunk["doc_id"], chunk["doc_type"], chunk["version"], chunk["date"],
                 chunk["person"], chunk["section"], chunk["text"], Vector(embedding)),
            )
        conn.commit()
        conn.close()
        return

    collection = get_collection()
    conn = get_fts_conn()

    collection.upsert(
        ids=[c["chunk_id"] for c in chunks],
        embeddings=embeddings,
        documents=texts,
        metadatas=[{
            "doc_id":   c["doc_id"],
            "doc_type": c["doc_type"],
            "version":  c["version"],
            "date":     c["date"],
            "person":   c["person"],
            "section":  c["section"],
        } for c in chunks],
    )

    for c in chunks:
        # FTS5 does not enforce uniqueness on chunk_id; remove an existing row
        # explicitly so repeated uploads do not duplicate keyword results.
        conn.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (c["chunk_id"],))
        conn.execute(
            "INSERT OR REPLACE INTO chunks_fts(chunk_id, text, doc_id, section) VALUES (?,?,?,?)",
            (c["chunk_id"], c["text"], c["doc_id"], c["section"]),
        )
        conn.execute(
            "INSERT OR REPLACE INTO chunks_meta VALUES (?,?,?,?,?,?,?,?)",
            (c["chunk_id"], c["doc_id"], c["doc_type"], c["version"],
             c["date"], c["person"], c["section"], c["text"]),
        )
    conn.commit()
    conn.close()


# ── public API ───────────────────────────────────────────────────────────────

def ingest_file(
    path: Path,
    display_name: str | None = None,
    defer_summary: bool = False,
    stored_name: str | None = None,
) -> dict:
    meta, text = parse_doc(path)
    chunks = chunk_doc(meta, text)
    index_chunks(chunks)
    filename = display_name or path.name
    doc_id = meta.get("doc_id", path.stem)
    summary = "" if defer_summary else get_or_create_summary(doc_id, filename, text)
    if using_supabase():
        conn = get_pg_conn()
        conn.execute(
            """INSERT INTO public.library_docs(doc_id,filename,summary,stored_name)
               VALUES (%s,%s,%s,%s)
               ON CONFLICT(doc_id) DO UPDATE SET filename=excluded.filename,
               summary=CASE WHEN excluded.summary<>'' THEN excluded.summary ELSE public.library_docs.summary END,
               stored_name=COALESCE(excluded.stored_name,public.library_docs.stored_name)""",
            (doc_id, filename, summary, stored_name),
        )
        conn.commit()
        conn.close()
        result = {"chunks": chunks, "summary": summary, "doc_id": doc_id}
        if defer_summary:
            result["summary_text"] = text
        return result

    conn = get_fts_conn()
    conn.execute("""
        INSERT INTO library_docs(doc_id, filename, summary, stored_name)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(doc_id) DO UPDATE SET
            filename=excluded.filename,
            summary=CASE WHEN excluded.summary <> '' THEN excluded.summary ELSE library_docs.summary END,
            stored_name=COALESCE(excluded.stored_name, library_docs.stored_name)
    """, (doc_id, filename, summary, stored_name))
    conn.commit()
    conn.close()
    result = {"chunks": chunks, "summary": summary, "doc_id": doc_id}
    if defer_summary:
        result["summary_text"] = text
    return result


def rename_document(doc_id: str, filename: str) -> None:
    if using_supabase():
        conn = get_pg_conn()
        conn.execute("UPDATE public.library_docs SET filename=%s WHERE doc_id=%s", (filename, doc_id))
        conn.execute("UPDATE public.doc_summaries SET filename=%s WHERE doc_id=%s", (filename, doc_id))
        conn.commit()
        conn.close()
        return
    conn = get_fts_conn()
    conn.execute("UPDATE doc_summaries SET filename=? WHERE doc_id=?", (filename, doc_id))
    conn.execute("UPDATE library_docs SET filename=? WHERE doc_id=?", (filename, doc_id))
    conn.commit()
    conn.close()


def ingest_directory(directory: Path) -> dict:
    """
    Ingest all supported files (.md, .pdf, .txt) in a directory.
    Returns {filename: {"chunk_count": int, "summary": str}}.
    """
    extensions = ["*.md", "*.pdf", "*.txt"]
    files = []
    for ext in extensions:
        files.extend(directory.glob(ext))

    summary_map = {}
    for f in files:
        result = ingest_file(f)
        summary_map[f.name] = {
            "chunk_count": len(result["chunks"]),
            "summary": result["summary"],
        }
        print(f"  [ok] {f.name} -> {len(result['chunks'])} chunks")
    return summary_map


# ── CLI ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent.parent / "data" / "demo"
    print(f"Ingesting: {target}")
    if target.is_dir():
        results = ingest_directory(target)
        total = sum(v["chunk_count"] for v in results.values())
        print(f"\nDone. Total chunks: {total}")
        for fname, info in results.items():
            if info["summary"]:
                safe = info['summary'].encode('ascii', 'replace').decode('ascii')
                print(f"\n  [{fname}]\n  {safe}")
    else:
        result = ingest_file(target)
        print(f"Done. {len(result['chunks'])} chunks indexed.")
        if result["summary"]:
            print(f"\nSummary:\n{result['summary']}")
