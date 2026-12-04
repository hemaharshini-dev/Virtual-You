"""Shared configuration and helpers for local and Supabase persistence."""

import os
from functools import lru_cache


def backend() -> str:
    value = os.environ.get("STORAGE_BACKEND", "local").strip().lower()
    if value not in {"local", "supabase"}:
        raise RuntimeError("STORAGE_BACKEND must be 'local' or 'supabase'.")
    return value


def using_supabase() -> bool:
    return backend() == "supabase"


def _require_supabase_config() -> None:
    missing = [name for name in ("SUPABASE_URL", "SUPABASE_DB_URL") if not os.environ.get(name)]
    if not (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")):
        missing.append("SUPABASE_SECRET_KEY")
    if missing:
        raise RuntimeError("Missing Supabase configuration: " + ", ".join(missing))


def get_pg_conn():
    """Open a direct PostgreSQL connection and register pgvector values."""
    _require_supabase_config()
    import psycopg
    from psycopg.rows import dict_row
    from pgvector.psycopg import register_vector

    conn = psycopg.connect(os.environ["SUPABASE_DB_URL"], row_factory=dict_row)
    # Supabase installs pgvector in `extensions`; include it in the connection's
    # search path so pgvector-python's standard type discovery can find it.
    conn.execute("SET search_path TO public, extensions")
    register_vector(conn)
    return conn


@lru_cache(maxsize=1)
def get_supabase_client():
    _require_supabase_config()
    from supabase import create_client

    secret_key = os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    return create_client(os.environ["SUPABASE_URL"], secret_key)


def upload_object(object_key: str, content: bytes, content_type: str) -> None:
    result = get_supabase_client().storage.from_("documents").upload(
        object_key,
        content,
        file_options={"content-type": content_type, "upsert": "true"},
    )
    if getattr(result, "error", None):
        raise RuntimeError(f"Supabase Storage upload failed: {result.error}")


def delete_object(object_key: str | None) -> None:
    if object_key:
        get_supabase_client().storage.from_("documents").remove([object_key])
