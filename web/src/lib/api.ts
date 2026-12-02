import type { DocSummary, EvalRun, Source } from "./types";

const BASE = "/api";

// ── query (streaming SSE) ────────────────────────────────────────────────────

export interface StreamEvent {
  type: "sources" | "token" | "done";
  sources?: Source[];
  text?: string;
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

export async function ingestDemo() {
  const res = await fetch(`${BASE}/ingest/demo`, { method: "POST" });
  return res.json();
}

export async function uploadFile(file: File) {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}/ingest/upload`, { method: "POST", body: form });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<{ filename: string; chunks: number; summary: string }>;
}

// ── library ──────────────────────────────────────────────────────────────────

export async function fetchSummaries(): Promise<DocSummary[]> {
  const res = await fetch(`${BASE}/library/summaries`);
  return res.json();
}

// ── evals ────────────────────────────────────────────────────────────────────

export async function fetchEvalRuns(): Promise<EvalRun[]> {
  const res = await fetch(`${BASE}/evals/results`);
  return res.json();
}
