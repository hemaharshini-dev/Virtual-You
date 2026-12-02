import { cn } from "@/lib/utils";

interface CitationChipProps {
  index: number;
  active?: boolean;
  onClick?: () => void;
}

export function CitationChip({ index, active, onClick }: CitationChipProps) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "inline-flex items-center justify-center w-5 h-5 text-[10px] font-bold rounded-full transition-all cursor-pointer select-none",
        active
          ? "bg-[var(--color-primary)] text-white"
          : "bg-[var(--color-surface-2)] text-[var(--color-text-muted)] hover:bg-[var(--color-primary)] hover:text-white"
      )}
    >
      {index}
    </button>
  );
}
