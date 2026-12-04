import { useState } from "react";
import { Sidebar, type Page } from "@/components/Sidebar";
import { AskPage } from "@/pages/Ask";
import { LibraryPage } from "@/pages/Library";
import { EvalDashboard } from "@/pages/EvalDashboard";

export default function App() {
  const [page, setPage] = useState<Page>("ask");

  return (
    <div className="flex h-screen overflow-hidden bg-[var(--color-background)]">
      <Sidebar current={page} onChange={setPage} />
      <main className="flex-1 overflow-hidden">
        {page === "ask" && <AskPage />}
        <div className={page === "library" ? "h-full" : "hidden"}>
          <LibraryPage />
        </div>
        {page === "eval" && <EvalDashboard />}
      </main>
    </div>
  );
}
