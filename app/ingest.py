"""
ingest.py — parse docs → section-aware chunks → ChromaDB (vectors) + SQLite FTS5 (BM25)

Flow:
  parse_doc() → chunk_doc() → index_chunks()
  ingest_file() and ingest_directory() are the public entry points.
"""

import re
import sqlite3
import hashlib
from pathlib import Path
from typing import Optional

import frontmatter
import pypdf
import chromadb
from sentence_transformers import SentenceTransformer

# ── config ───────────────────────────────────────────────────────────────────
# Paths are relative to the project root (one level above /app)
CHROMA_PATH = Path(__file__).parent.parent / "chroma_db"
SQLITE_PATH = Path(__file__).parent.parent / "fts.db"

# bge-small-en-v1.5: 33M params, 512-dim, fast on CPU, strong for retrieval
EMBED_MODEL = "BAAI/bge-small-en-v1.5"

# CHUNK_SIZE in approximate tokens (1 token ≈ 4 chars).
# 400 tokens keeps chunks small enough for precise retrieval but large enough
# to carry full context. Tune this in Weekend 2 experiments.
CHUNK_SIZE = 400
CHUNK_OVERLAP = 80   # ~20% overlap so sentences don't get cut at boundaries


# ── singleton models ─────────────────────────────────────────────────────────
# Load once per process — embedding models are expensive to initialise.
# Both ingest.py and retrieve.py share these via import.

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
    global _chroma_collection
    if _chroma_collection is None:
        client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        _chroma_collection = client.get_or_create_collection(
            name="virtual_you",
            metadata={"hnsw:space": "cosine"},
        )
    return _chroma_collection


# ── SQLite FTS5 setup ────────────────────────────────────────────────────────

def get_fts_conn() -> sqlite3.Connection:
    """
    Opens (or creates) the SQLite DB with two tables:
    - chunks_fts: virtual FTS5 table for BM25 keyword search.
      porter ascii tokenizer: stems words (running→run) and lowercases.
    - chunks_meta: regular table storing full chunk data for retrieval.
      FTS5 only stores what it needs for search; we need the full text + metadata
      when assembling results, so we keep a parallel metadata table.
    """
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
    conn.commit()
    return conn


# ── parsing ──────────────────────────────────────────────────────────────────

def parse_markdown(path: Path) -> tuple[dict, str]:
    """
    python-frontmatter splits YAML front matter from the body.
    Front matter carries doc_id, version, date, person — used as chunk metadata.
    Returns (metadata dict, body text).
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
        "doc_id": path.stem,
        "doc_type": "pdf",
        "version": 1,
        "date": "",
        "person": "",
    }, text


def parse_doc(path: Path) -> tuple[dict, str]:
    """Dispatch to the right parser based on file extension."""
    if path.suffix in {".md", ".markdown"}:
        return parse_markdown(path)
    if path.suffix == ".pdf":
        return parse_pdf(path)
    raise ValueError(f"Unsupported file type: {path.suffix}")


# ── section-aware chunking ───────────────────────────────────────────────────

def _split_into_sections(text: str) -> list[tuple[str, str]]:
    """
    Split markdown body into (heading, body) pairs using H1/H2/H3 headings.

    Why section-aware instead of pure sliding window?
    A chunk that crosses a section boundary (e.g. half Experience, half Education)
    confuses the retriever — the embedding averages two unrelated topics.
    Keeping chunks within sections improves precision.

    Falls back to a single "document" section if no headings are found (e.g. plain PDFs).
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
        # Skip empty sections (headings with no content)
        if body:
            sections.append((heading, body))
    return sections


def _sliding_chunks(text: str, size: int, overlap: int) -> list[str]:
    """
    Sliding window over character-level text.
    size and overlap are in approximate tokens; multiply by 4 to get chars.

    Overlap ensures that a sentence split across a chunk boundary still
    appears fully in at least one chunk.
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
    # Filter out empty strings that can appear at the tail
    return [c for c in chunks if c]


def chunk_doc(meta: dict, text: str) -> list[dict]:
    """
    Two-level chunking strategy:
    1. Split the document into sections by markdown heading.
    2. Within each section, apply a sliding window if the section is long.

    Each chunk gets a stable MD5 ID derived from doc_id + section + position + prefix.
    Stable IDs mean re-ingesting the same doc is idempotent (upsert, not duplicate).
    """
    sections = _split_into_sections(text)
    chunks = []

    for section_heading, section_text in sections:
        sub_chunks = _sliding_chunks(section_text, CHUNK_SIZE, CHUNK_OVERLAP)

        for i, chunk_text in enumerate(sub_chunks):
            # Stable ID: same content always produces the same hash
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
    - ChromaDB: stores embeddings + metadata for vector search
    - SQLite FTS5: stores text for BM25 keyword search

    We use upsert (INSERT OR REPLACE) so re-ingesting a doc updates
    existing chunks rather than creating duplicates.

    Batch-encode all texts at once — sentence-transformers is much faster
    with a batch than one-by-one.
    """
    if not chunks:
        return

    embedder = get_embedder()
    collection = get_collection()
    conn = get_fts_conn()

    # Batch encode — normalize_embeddings=True is required for cosine similarity
    texts = [c["text"] for c in chunks]
    embeddings = embedder.encode(texts, normalize_embeddings=True).tolist()

    # ChromaDB upsert: ids must be unique strings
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

    # SQLite FTS5 upsert — two tables: one for search, one for metadata lookup
    for c in chunks:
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

def ingest_file(path: Path) -> list[dict]:
    """Parse, chunk, and index a single file. Returns the list of chunks."""
    meta, text = parse_doc(path)
    chunks = chunk_doc(meta, text)
    index_chunks(chunks)
    return chunks


def ingest_directory(directory: Path) -> dict:
    """Ingest all .md and .pdf files in a directory. Returns {filename: chunk_count}."""
    files = list(directory.glob("*.md")) + list(directory.glob("*.pdf"))
    summary = {}
    for f in files:
        chunks = ingest_file(f)
        summary[f.name] = len(chunks)
        print(f"  [ok] {f.name} -> {len(chunks)} chunks")
    return summary


# ── CLI ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent.parent / "data" / "demo"
    print(f"Ingesting: {target}")
    if target.is_dir():
        summary = ingest_directory(target)
        print(f"\nDone. Total chunks: {sum(summary.values())}", flush=True)
    else:
        chunks = ingest_file(target)
        print(f"Done. {len(chunks)} chunks indexed.")
