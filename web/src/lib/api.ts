import type { DocSummary, EvalRun, Source } from "./types";

const BASE = "/api";

// ── query (streaming SSE) ────────────────────────────────────────────────────

export interface StreamEvent {
  type: "sources" | "token" | "error" | "done";
  sources?: Source[];
  text?: string;
  message?: string;
  low_confidence?: boolean;
}

export async function* streamQuery(
  query: string,
  topK = 5
): AsyncGenerator<StreamEvent> {
  const res = await fetch(`${BASE}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, top_k: topK, stream: true }),
  });

  if (!res.ok) throw new Error(`Query failed: ${res.status}`);

  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    // SSE lines are separated by \n\n
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";

    for (const part of parts) {
      const line = part.replace(/^data: /, "").trim();
      if (line) yield JSON.parse(line) as StreamEvent;
    }
  }
}

// ── ingest ───────────────────────────────────────────────────────────────────

export async function uploadFile(file: File) {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}/ingest/upload`, { method: "POST", body: form });
  const contentType = res.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    throw new Error(`Server error (${res.status})`);
  }
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail ?? `Server error (${res.status})`);
  return data as { doc_id: string; filename: string; chunks: number; summary: string };
}

// ── library ──────────────────────────────────────────────────────────────────

export async function fetchSummaries(): Promise<DocSummary[]> {
  try {
    const res = await fetch(`${BASE}/library/summaries`);
    if (!res.ok) return [];
    return res.json();
  } catch {
    return [];
  }
}

export async function renameDoc(doc_id: string, filename: string) {
  const res = await fetch(`${BASE}/library/rename`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc_id, filename }),
  });
  if (!res.ok) throw new Error("Rename failed");
}

export async function deleteDoc(doc_id: string) {
  const res = await fetch(`${BASE}/library/delete`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doc_id }),
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail ?? "Delete failed");
  }
}

// ── evals ────────────────────────────────────────────────────────────────────

export async function fetchEvalRuns(): Promise<EvalRun[]> {
  const res = await fetch(`${BASE}/evals/results`);
  return res.json();
}
