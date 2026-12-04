"""Copy existing local Library uploads and indexes into the configured Supabase project."""

import mimetypes
import os
from pathlib import Path

# Read the current local Library first, regardless of the default in .env.
os.environ["STORAGE_BACKEND"] = "local"

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")
os.environ["STORAGE_BACKEND"] = "local"

from ingest import LIBRARY_FILES_PATH, get_fts_conn, ingest_file
from persistence import upload_object, get_pg_conn


def main() -> None:
    conn = get_fts_conn()
    rows = conn.execute("SELECT doc_id,filename,summary,stored_name FROM library_docs ORDER BY created_at DESC").fetchall()
    conn.close()
    documents = [dict(zip(("doc_id", "filename", "summary", "stored_name"), row)) for row in rows]
    local_root = LIBRARY_FILES_PATH.resolve()
    os.environ["STORAGE_BACKEND"] = "supabase"

    migrated = 0
    skipped = 0
    for document in documents:
        stored_name = document.get("stored_name")
        if not stored_name:
            skipped += 1
            print(f"[skip] {document['filename']}: no saved-upload path in the local Library")
            continue

        path = (local_root / stored_name).resolve()
        if path.parent != local_root or not path.is_file():
            skipped += 1
            print(f"[skip] {document['filename']}: saved upload was not found")
            continue

        content = path.read_bytes()
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        try:
            upload_object(stored_name, content, content_type)
            result = ingest_file(path, display_name=document["filename"], defer_summary=True, stored_name=stored_name)
            conn = get_pg_conn()
            conn.execute(
                "UPDATE public.library_docs SET summary=%s,filename=%s WHERE doc_id=%s",
                (document["summary"], document["filename"], result["doc_id"]),
            )
            conn.commit()
            conn.close()
        except Exception:
            from persistence import delete_object
            delete_object(stored_name)
            raise

        migrated += 1
        print(f"[ok] {document['filename']} -> {len(result['chunks'])} chunks")

    print(f"Migration finished: {migrated} migrated, {skipped} skipped.")


if __name__ == "__main__":
    main()
