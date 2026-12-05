import { useEffect, useState } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  Legend, ResponsiveContainer,
} from "recharts";
import { fetchEvalRuns } from "@/lib/api";
import type { EvalRun } from "@/lib/types";
import { Button } from "@/components/Button";
import { RefreshCw, AlertCircle } from "lucide-react";
import { cn } from "@/lib/utils";

function MetricBadge({ value, threshold = 0.8 }: { value: number; threshold?: number }) {
  return (
    <span
      className={cn(
        "font-mono text-sm font-semibold",
        value >= threshold
          ? "text-[var(--color-success)]"
          : value >= threshold * 0.8
          ? "text-[var(--color-warning)]"
          : "text-[var(--color-danger)]"
      )}
    >
      {value.toFixed(4)}
    </span>
  );
}

export function EvalDashboard() {
  const [runs, setRuns] = useState<EvalRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<EvalRun | null>(null);
  const usesOldFixture = (run: EvalRun) => run.storage_mode === "isolated-demo" && !run.corpus_version;
  const usesLegacyMetrics = (run: EvalRun) => run.metric_version !== 2;

  const load = async () => {
    setLoading(true);
    const data = await fetchEvalRuns();
    // Filter to retrieval runs only (not faithfulness)
    const retrieval = data.filter((r) => !r.label?.includes("faithfulness"));
    setRuns(retrieval);
    if (retrieval.length) setSelected(retrieval[retrieval.length - 1]);
    setLoading(false);
  };

  useEffect(() => { load(); }, []);

  // Shape data for Recharts — one point per run
  const chartData = runs.map((r) => ({
    label: [usesOldFixture(r) && "old fixture", usesLegacyMetrics(r) && "old metrics"].filter(Boolean).length
      ? `${r.label} (${[usesOldFixture(r) && "old fixture", usesLegacyMetrics(r) && "old metrics"].filter(Boolean).join(", ")})`
      : r.label,
    "recall@1": r.metrics["recall@1"],
    "recall@3": r.metrics["recall@3"],
    "recall@5": r.metrics["recall@5"],
    mrr: r.metrics.mrr,
  }));

  const failures = selected?.per_question.filter(
    (q) => (q["recall@5"] ?? 1) === 0
  ) ?? [];

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-[var(--color-text)]">Eval Dashboard</h1>
          <p className="text-sm text-[var(--color-text-muted)] mt-0.5">
            Retrieval metrics across all runs
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={load}>
          <RefreshCw size={13} />
          Refresh
        </Button>
      </div>

      {loading && (
        <p className="text-sm text-[var(--color-text-muted)]">Loading…</p>
      )}

      {!loading && runs.length === 0 && (
        <div className="text-center py-16 text-[var(--color-text-muted)]">
          <p className="text-sm">No eval results yet.</p>
          <p className="text-xs mt-1">Run <code className="bg-[var(--color-surface-2)] px-1 rounded">python evals/run_eval.py</code> to generate results.</p>
        </div>
      )}

      {runs.length > 0 && (
        <>
          {selected && (usesOldFixture(selected) || usesLegacyMetrics(selected)) && (
            <p className="rounded border border-[var(--color-warning)]/30 bg-[var(--color-warning)]/10 p-3 text-sm text-[var(--color-warning)]">
              {usesOldFixture(selected) && "This isolated run used an older synthetic corpus version. "}
              {usesLegacyMetrics(selected) && "This run used the earlier abstention metric, which counted only unanswerable questions. "}
              Rerun with <code>python evals/run_eval.py --isolated</code> before comparing it with current results.
            </p>
          )}
          {/* Recall@k chart */}
          <div className="p-5 rounded-[var(--radius-lg)] border border-[var(--color-border)] bg-[var(--color-surface)]">
            <p className="text-sm font-semibold text-[var(--color-text)] mb-4">
              Recall@k over runs
            </p>
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "var(--color-text-muted)" }} />
                <YAxis domain={[0, 1]} tick={{ fontSize: 11, fill: "var(--color-text-muted)" }} />
                <Tooltip
                  contentStyle={{
                    background: "var(--color-surface-2)",
                    border: "1px solid var(--color-border)",
                    borderRadius: "8px",
                    fontSize: 12,
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line type="monotone" dataKey="recall@1" stroke="#7c6af7" strokeWidth={2} dot />
                <Line type="monotone" dataKey="recall@3" stroke="#06b6d4" strokeWidth={2} dot />
                <Line type="monotone" dataKey="recall@5" stroke="#22c55e" strokeWidth={2} dot />
                <Line type="monotone" dataKey="mrr" stroke="#f59e0b" strokeWidth={2} dot strokeDasharray="4 2" />
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Experiment comparison table */}
          <div className="rounded-[var(--radius-lg)] border border-[var(--color-border)] overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-[var(--color-surface-2)] border-b border-[var(--color-border)]">
                  {["Run", "recall@1", "recall@3", "recall@5", "MRR", "Abstain acc."].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-[var(--color-text-muted)] uppercase tracking-wider">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr
                    key={run.timestamp}
                    onClick={() => setSelected(run)}
                    className={cn(
                      "border-b border-[var(--color-border)] cursor-pointer transition-colors",
                      selected?.timestamp === run.timestamp
                        ? "bg-[var(--color-primary)]/10"
                        : "hover:bg-[var(--color-surface-2)]"
                    )}
                  >
                    <td className="px-4 py-3 text-[var(--color-text)] font-medium">
                      {run.label}
                      {usesOldFixture(run) && <span className="ml-2 rounded bg-[var(--color-warning)]/15 px-1.5 py-0.5 text-[10px] font-normal text-[var(--color-warning)]">old fixture</span>}
                      {usesLegacyMetrics(run) && <span className="ml-2 rounded bg-[var(--color-warning)]/15 px-1.5 py-0.5 text-[10px] font-normal text-[var(--color-warning)]">old metric</span>}
                    </td>
                    <td className="px-4 py-3"><MetricBadge value={run.metrics["recall@1"]} threshold={0.5} /></td>
                    <td className="px-4 py-3"><MetricBadge value={run.metrics["recall@3"]} /></td>
                    <td className="px-4 py-3"><MetricBadge value={run.metrics["recall@5"]} /></td>
                    <td className="px-4 py-3"><MetricBadge value={run.metrics.mrr} /></td>
                    <td className="px-4 py-3 text-[var(--color-text-muted)] text-xs">
                      {run.metrics.abstention_accuracy != null
                        ? run.metrics.abstention_accuracy.toFixed(4)
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {selected && selected.metric_version === 2 && selected.metrics.abstention_precision != null && (
            <p className="text-xs text-[var(--color-text-muted)]">
              Abstention precision {selected.metrics.abstention_precision.toFixed(3)} · recall {selected.metrics.abstention_recall?.toFixed(3)} · F1 {selected.metrics.abstention_f1?.toFixed(3)}
            </p>
          )}

          {/* Failures for selected run */}
          {selected && (
            <div className="space-y-3">
              <p className="text-sm font-semibold text-[var(--color-text)]">
                Failures in "{selected.label}"
                <span className="ml-2 text-xs font-normal text-[var(--color-text-muted)]">
                  (recall@5 = 0)
                </span>
              </p>
              {failures.length === 0 ? (
                <p className="text-sm text-[var(--color-success)]">No failures — all questions retrieved correctly.</p>
              ) : (
                failures.map((q) => (
                  <div
                    key={q.id}
                    className="flex gap-3 p-3 rounded-[var(--radius-md)] border border-[var(--color-danger)]/30 bg-[var(--color-danger)]/5"
                  >
                    <AlertCircle size={15} className="text-[var(--color-danger)] shrink-0 mt-0.5" />
                    <div>
                      <p className="text-sm text-[var(--color-text)]">{q.question}</p>
                      <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
                        [{q.id}] · {q.type} · expected: {q.expected_doc_ids?.join(", ") ?? "—"}
                      </p>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
