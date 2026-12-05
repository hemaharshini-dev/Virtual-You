import { useState } from "react";
import { BriefcaseBusiness, Loader2, Search } from "lucide-react";
import { Button } from "@/components/Button";
import { cn } from "@/lib/utils";
import { discoverJobs, extractResumeProfile, type JobMatch } from "@/lib/jobDiscovery";

export function JobMatchesPage() {
  const [file, setFile] = useState<File | null>(null);
  const [matches, setMatches] = useState<JobMatch[]>([]);
  const [searchTerms, setSearchTerms] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [searched, setSearched] = useState(false);

  const findJobs = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    setSearched(false);
    setMatches([]);
    try {
      const profile = await extractResumeProfile(file);
      const terms = [...profile.target_roles.slice(0, 3), ...profile.skills.slice(0, 5)];
      setSearchTerms(terms);
      const result = await discoverJobs(profile);
      setMatches(result.matches);
      setSearched(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not find matching jobs.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-5xl space-y-6">
        <header>
          <div className="flex items-center gap-2">
            <BriefcaseBusiness size={19} className="text-[var(--color-primary)]" />
            <h1 className="text-xl font-semibold text-[var(--color-text)]">Find jobs from your resume</h1>
          </div>
          <p className="mt-1 text-sm text-[var(--color-text-muted)]">Upload your resume to find and rank matching remote jobs from Jobicy. No board token or saved profile needed.</p>
        </header>

        <form onSubmit={findJobs} className="space-y-4 rounded-[var(--radius-lg)] border border-[var(--color-border)] bg-[var(--color-surface)] p-5">
          <div>
            <label className="mb-1.5 block text-sm font-medium text-[var(--color-text)]" htmlFor="resume-jobs">Resume file</label>
            <input id="resume-jobs" type="file" accept=".pdf,.txt,.md,.markdown" required disabled={busy} onChange={(event) => { setFile(event.target.files?.[0] ?? null); setMatches([]); setSearched(false); setError(""); }} className="block w-full text-sm text-[var(--color-text-muted)] file:mr-3 file:rounded file:border-0 file:bg-[var(--color-surface-2)] file:px-3 file:py-2 file:text-sm file:text-[var(--color-text)]" />
          </div>
          <p className="text-xs leading-relaxed text-[var(--color-text-muted)]">The resume text is sent to Groq to extract job-search keywords. The file is deleted after parsing, and the extracted profile is held only in memory for matching. Jobicy receives only role and skill keywords—not your resume, name, or full profile. This feed contains remote jobs and links to Jobicy listings.</p>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={!file || busy}>
              {busy ? <Loader2 size={15} className="mr-2 animate-spin" /> : <Search size={15} className="mr-2" />}
              {busy ? "Finding matches…" : "Find matching jobs"}
            </Button>
            {error && <p role="alert" className="text-sm text-[var(--color-danger)]">{error}</p>}
          </div>
        </form>

        {searched && (
          <section className="space-y-3">
            <div>
              <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--color-text-muted)]">Recommended remote jobs · {matches.length}</h2>
              {searchTerms.length > 0 && <p className="mt-1 text-xs text-[var(--color-text-muted)]">Search terms from your resume: {searchTerms.join(", ")}</p>}
            </div>
            {matches.length === 0 ? (
              <p className="rounded-[var(--radius-lg)] border border-dashed border-[var(--color-border)] p-8 text-center text-sm text-[var(--color-text-muted)]">No recent listings matched those resume keywords. Try a resume with clearly stated role titles and skills.</p>
            ) : matches.map((match) => (
              <article key={match.job.job_id} className="rounded-[var(--radius-lg)] border border-[var(--color-border)] bg-[var(--color-surface)] p-4">
                <div className="flex flex-wrap items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <h3 className="font-semibold text-[var(--color-text)]">{match.job.title}</h3>
                    <p className="mt-1 text-sm text-[var(--color-text-muted)]">{[match.job.company, match.job.location, "Remote"].filter(Boolean).join(" · ")}</p>
                    {match.job.source_url && <a href={match.job.source_url} target="_blank" rel="noreferrer" className="mt-2 inline-block text-xs text-[var(--color-primary)] underline">View on Jobicy</a>}
                  </div>
                  <div className="text-right">
                    <span className="text-lg font-semibold text-[var(--color-primary)]">{match.score}%</span>
                    <p className="text-[10px] text-[var(--color-text-muted)]">profile match</p>
                  </div>
                </div>
                <p className="mt-3 line-clamp-4 whitespace-pre-wrap text-sm leading-relaxed text-[var(--color-text-muted)]">{match.job.description}</p>
                <div className="mt-3 grid gap-3 text-xs md:grid-cols-2">
                  <div>
                    <p className="mb-1 font-medium text-[var(--color-text)]">Skills detected in this listing</p>
                    <p className="text-[var(--color-text-muted)]">{match.job.preferred_skills.join(", ") || "No known skill keywords detected"}</p>
                  </div>
                  <div>
                    <p className="mb-1 font-medium text-[var(--color-text)]">Skills matching your resume</p>
                    <p className={cn("text-[var(--color-text-muted)]", match.matched_preferred_skills.length === 0 && "text-[var(--color-warning)]")}>
                      {match.matched_preferred_skills.join(", ") || "No keyword overlap detected"}
                    </p>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {Object.entries(match.components).map(([key, value]) => (
                    <span key={key} className="rounded-full bg-[var(--color-surface-2)] px-2 py-1 text-[10px] text-[var(--color-text-muted)]">{key.replaceAll("_", " ")}: {value}%</span>
                  ))}
                </div>
              </article>
            ))}
          </section>
        )}
      </div>
    </div>
  );
}
