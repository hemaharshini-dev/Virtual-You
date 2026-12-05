# Resume-Based Job Discovery

Virtual You can extract a temporary set of role and skill keywords from an uploaded resume, search Jobicy's public remote-jobs feed, then rank the returned postings locally. There is no saved career profile, conversational Career Agent, or per-company board-token setup.

## Flow

1. The user uploads a text-based PDF, Markdown, or text resume.
2. FastAPI parses it from a temporary file and removes that file after parsing.
3. Groq extracts a structured resume profile. The app keeps this result in memory only.
4. The browser submits only skills, target roles, preferred locations, and work modes to the app's matching endpoint.
5. The server queries Jobicy using only role and skill keywords, caches the public response in memory for one hour, and ranks the jobs locally.
6. The UI links to each canonical Jobicy listing and retains Jobicy attribution.

## Provider limits

- The Jobicy public endpoint requires no API key and returns remote jobs only.
- The public feed covers a seven-day publication window and has a three-hour publication delay. It does not represent every open job.
- Results are limited to 100 fetched listings per query; the UI shows the best 30 local matches.
- The public listing URL points to Jobicy. Users follow that listing for the application details.
- The Jobicy API documentation asks integrations to preserve attribution, cache appropriately, and avoid automated sync passes more frequently than once per hour.
- Greenhouse and Lever APIs expose jobs by employer board. They do not provide global all-company search, so this product does not request company board tokens or slugs.

## Privacy

Resume text is sent to the configured Groq API for extraction. The original upload is removed after parsing. The app does not save the extracted profile to local files or Supabase. The full profile is not sent to Jobicy: only the selected role and skill terms are used in the provider query. Supabase's former `career_profiles` table is no longer created by the schema; the previously saved profile row was deleted separately. Existing legacy job rows are not used by this flow.

## Local implementation

- `app/resume_profile.py`: temporary resume schema and Groq extraction.
- `app/job_sources.py`: Jobicy API request, one-hour in-memory cache, and local skill keyword detection.
- `app/career_jobs.py`: transient posting model and deterministic ranking.
- `app/api.py`: resume extraction and job discovery endpoints.
- `web/src/pages/JobMatches.tsx`: resume upload and ranked posting list.
