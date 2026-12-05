-- Run in Supabase Dashboard → SQL Editor. Safe to rerun after schema updates.
create extension if not exists vector with schema extensions;

create table if not exists public.library_docs (
    doc_id text primary key,
    filename text not null,
    summary text not null default '',
    stored_name text,
    created_at timestamptz not null default now()
);

create table if not exists public.doc_summaries (
    content_hash text primary key,
    doc_id text not null,
    filename text not null,
    summary text not null,
    created_at timestamptz not null default now()
);

create table if not exists public.chunks (
    chunk_id text primary key,
    doc_id text not null references public.library_docs(doc_id) on delete cascade,
    doc_type text,
    version integer,
    date text,
    person text,
    section text,
    text text not null,
    embedding extensions.vector(384) not null,
    search_vector tsvector generated always as (to_tsvector('english', coalesce(text, ''))) stored
);

create index if not exists chunks_search_vector_idx on public.chunks using gin (search_vector);
create index if not exists chunks_embedding_idx on public.chunks using hnsw (embedding extensions.vector_cosine_ops);
create index if not exists chunks_doc_id_idx on public.chunks (doc_id);

-- The app uses the server-side PostgreSQL connection. Keep these tables
-- unavailable through the public Supabase API unless authenticated policies
-- are deliberately added later.
alter table public.library_docs enable row level security;
alter table public.doc_summaries enable row level security;
alter table public.chunks enable row level security;

-- Private bucket for original uploads. Access is via the backend service key.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('documents', 'documents', false, 52428800, array['application/pdf', 'text/plain', 'text/markdown'])
on conflict (id) do update set public = false, file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;
