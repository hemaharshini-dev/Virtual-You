import { cn } from "@/lib/utils";
import type { Source } from "@/lib/types";

interface SourcePanelProps {
  sources: Source[];
  activeIndex: number | null;
  onSelect: (index: number) => void;
}

export function SourcePanel({ sources, activeIndex, onSelect }: SourcePanelProps) {
  if (!sources.length) return null;

  return (
    <div className="flex flex-col gap-2 h-full overflow-y-auto pr-1">
      <p className="text-xs font-semibold text-[var(--color-text-muted)] uppercase tracking-wider mb-1">
        Sources
      </p>
      {sources.map((src) => (
        <button
          key={src.index}
          onClick={() => onSelect(src.index)}
          className={cn(
            "text-left p-3 rounded-[var(--radius-md)] border transition-all",
            activeIndex === src.index
              ? "border-[var(--color-primary)] bg-[var(--color-primary)]/10"
              : "border-[var(--color-border)] bg-[var(--color-surface)] hover:border-[var(--color-primary)]/50"
          )}
        >
          {/* Header: citation number + doc + section */}
          <div className="flex items-center gap-2 mb-1.5">
            <span className="flex-shrink-0 w-5 h-5 rounded-full bg-[var(--color-primary)] text-white text-[10px] font-bold flex items-center justify-center">
              {src.index}
            </span>
            <span className="text-xs font-medium text-[var(--color-text)] truncate">
              {src.doc_id}
            </span>
            <span className="text-[10px] text-[var(--color-text-muted)] truncate">
              › {src.section}
            </span>
          </div>

          {/* Chunk preview */}
          <p className="text-xs text-[var(--color-text-muted)] line-clamp-3 leading-relaxed">
            {src.text}
          </p>

          {/* Relevance score */}
          <div className="mt-2 flex items-center gap-1.5">
            <div className="flex-1 h-1 rounded-full bg-[var(--color-border)]">
              <div
                className="h-1 rounded-full bg-[var(--color-primary)]"
                style={{ width: `${Math.min(Math.max((src.score + 10) / 20, 0), 1) * 100}%` }}
              />
            </div>
            <span className="text-[10px] text-[var(--color-text-muted)]">
              {src.score.toFixed(2)}
            </span>
          </div>
        </button>
      ))}
    </div>
  );
}
