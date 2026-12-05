export type WorkMode = "remote" | "hybrid" | "on-site";

export interface ResumeProfile {
  skills: string[];
  target_roles: string[];
  preferred_locations: string[];
  work_modes: WorkMode[];
}

export interface JobPosting {
  job_id: string;
  title: string;
  company: string;
  location: string;
  work_mode: "remote" | "hybrid" | "on-site" | "unspecified";
  description: string;
  required_skills: string[];
  preferred_skills: string[];
  created_at: string;
  source_url: string;
}

export interface JobMatch {
  job: JobPosting;
  score: number;
  components: Record<string, number>;
  matched_required_skills: string[];
  missing_required_skills: string[];
  matched_preferred_skills: string[];
}

export async function extractResumeProfile(file: File): Promise<ResumeProfile> {
  const body = new FormData();
  body.append("file", file);
  const response = await fetch("/api/career/resume/extract", { method: "POST", body });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail ?? "Could not extract search terms from this resume.");
  return data;
}

export async function discoverJobs(profile: ResumeProfile): Promise<{ source: string; count: number; matches: JobMatch[] }> {
  const response = await fetch("/api/career/jobs/discover", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      skills: profile.skills,
      target_roles: profile.target_roles,
      preferred_locations: profile.preferred_locations,
      work_modes: profile.work_modes,
    }),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail ?? "Could not find matching jobs.");
  return data;
}
