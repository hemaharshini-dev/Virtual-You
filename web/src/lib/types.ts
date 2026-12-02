export interface Source {
  index: number;
  doc_id: string;
  section: string;
  text: string;
  score: number;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  low_confidence?: boolean;
  timestamp: Date;
}

export interface DocSummary {
  doc_id: string;
  filename: string;
  summary: string;
  created_at: string;
}

export interface EvalRun {
  timestamp: string;
  label: string;
  use_reranker: boolean;
  metrics: {
    "recall@1": number;
    "recall@3": number;
    "recall@5": number;
    mrr: number;
    abstention_accuracy: number | null;
  };
  per_question: PerQuestion[];
}

export interface PerQuestion {
  id: string;
  type: string;
  question: string;
  retrieved_doc_ids?: string[];
  expected_doc_ids?: string[];
  "recall@1"?: number;
  "recall@3"?: number;
  "recall@5"?: number;
  mrr?: number;
  abstained?: boolean;
}
