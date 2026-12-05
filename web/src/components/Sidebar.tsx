import { cn } from "@/lib/utils";
import { MessageSquare, Library, BarChart2, BriefcaseBusiness } from "lucide-react";

export type Page = "ask" | "library" | "jobs" | "eval";

interface SidebarProps {
  current: Page;
  onChange: (page: Page) => void;
}

const NAV = [
  { id: "ask" as Page, label: "Ask", icon: MessageSquare },
  { id: "library" as Page, label: "Library", icon: Library },
  { id: "jobs" as Page, label: "Job Matches", icon: BriefcaseBusiness },
  { id: "eval" as Page, label: "Evals", icon: BarChart2 },
];

export function Sidebar({ current, onChange }: SidebarProps) {
  return (
    <aside className="flex flex-col w-56 shrink-0 border-r border-[var(--color-border)] bg-[var(--color-surface)] h-screen sticky top-0">
      {/* Logo */}
      <div className="px-5 py-5 border-b border-[var(--color-border)]">
        <span className="text-base font-bold text-[var(--color-text)]">Virtual You</span>
        <p className="text-xs text-[var(--color-text-muted)] mt-0.5">RAG over your docs</p>
      </div>

      {/* Nav */}
      <nav className="flex flex-col gap-1 p-3 flex-1">
        {NAV.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => onChange(id)}
            className={cn(
              "flex items-center gap-3 px-3 py-2.5 rounded-[var(--radius-md)] text-sm font-medium transition-all text-left",
              current === id
                ? "bg-[var(--color-primary)]/15 text-[var(--color-primary)]"
                : "text-[var(--color-text-muted)] hover:text-[var(--color-text)] hover:bg-[var(--color-surface-2)]"
            )}
          >
            <Icon size={16} />
            {label}
          </button>
        ))}
      </nav>

      {/* Demo mode badge */}
      <div className="p-3 border-t border-[var(--color-border)]">
        <div className="flex items-center gap-2 px-3 py-2 rounded-[var(--radius-md)] bg-[var(--color-warning)]/10 border border-[var(--color-warning)]/20">
          <div className="w-1.5 h-1.5 rounded-full bg-[var(--color-warning)] animate-pulse" />
          <span className="text-xs text-[var(--color-warning)] font-medium">Demo mode</span>
        </div>
      </div>
    </aside>
  );
}
