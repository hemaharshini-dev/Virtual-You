# Run Virtual You

This GitHub repository contains the app source code; it is not a hosted app. Follow this guide to run your own copy on your computer. Your uploads and search index will use the Supabase project that you configure.

## What you need

- Git
- Docker Desktop on Windows or macOS, or Docker Engine on Linux
- A Supabase account and project for persistent files and data
- A Groq API key for answer generation and document summaries

With Docker, you do not need to install Python or Node.js on your computer. The first image build and first use may take a while because the app installs its dependencies and downloads its embedding and reranking models.

## 1. Get the project

Clone the public repository and enter its folder:

```shell
git clone https://github.com/hemaharshini-dev/Virtual-You.git
cd Virtual-You
```

Create your own environment file:

**Windows PowerShell**

```powershell
Copy-Item .env.example .env
```

**macOS / Linux**

```shell
cp .env.example .env
```

## 2. Create your Supabase database

1. Create a Supabase project.
2. Open its **SQL Editor**, create a query, paste the full contents of [`../supabase/schema.sql`](../supabase/schema.sql), and run it. This creates the app tables and indexes plus the private `documents` file bucket.
3. Copy the **Project URL** and a server-side **Secret key** from **Settings → API Keys**. Do not use the publishable key.
4. In **Connect**, copy the **Session pooler** PostgreSQL connection string. Use the exact username Supabase provides; it normally has the form `postgres.<project-ref>`, with port `5432`.

Each person running the project should use their own Supabase project and credentials. Do not use credentials copied from another person or put a Secret key in frontend code.

## 3. Configure `.env`

Open `.env` and set these values:

```env
STORAGE_BACKEND=supabase
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_SECRET_KEY=your-server-side-secret-key
SUPABASE_DB_URL=postgresql://postgres.your-project-ref:encoded-password@your-session-pooler-host:5432/postgres
GROQ_API_KEY=your-groq-api-key
```

Replace every example value with a value from your own accounts. In `SUPABASE_DB_URL`, URL-encode reserved characters in the database password, and replace only the password placeholder. Keep the full connection URL private because it contains the database password.

`.env` is excluded from Git. Do not commit it, send it to other users, or paste its contents into an issue. The Secret key and database URL grant backend access to your Supabase project.

For Docker, configure `GROQ_API_KEY` to enable answer generation and background summaries. Without it, the app falls back to Ollama at `localhost:11434`; inside Docker, that address is the container itself, so Ollama must be made reachable from the container.

## 4. Build and run

Run these commands from the repository root:

```shell
docker build -t virtual-you .
docker run --rm --name virtual-you -p 8000:8000 --env-file .env virtual-you
```

Keep the terminal running and open [http://localhost:8000](http://localhost:8000). Upload a PDF, Markdown, or text file in **Library**, then ask a question in **Ask**.

The Docker container is replaceable; Supabase keeps the originals, summaries, chunks, embeddings, and search data. Stop the app with **Ctrl+C**. Start it again with the `docker run` command above. The Library list loads when the app opens and remains available as you switch tabs.

## Local-only storage

If you intentionally want data stored only on the machine running Docker, set `STORAGE_BACKEND=local`. Local files and indexes live inside the container unless you mount a Docker volume. They will not be available in another user’s copy. For persistent shared data, use your own Supabase project.

## Sharing and privacy

This app currently has no login or per-user access controls. The API permits uploads, queries, renames, and deletes without authentication. Keep the app on your own computer unless you have added appropriate authentication and access control. Do not expose an instance containing private documents to the public internet. Anyone who can reach an unprotected instance may access or change its library.

The repository’s GitHub Actions workflow publishes a Docker image to GHCR; it does not host a running app or provide a public URL. Hugging Face Docker Spaces require a paid plan. If you want a public URL, choose a host that supports this Docker app and add authentication before uploading private documents.

## Troubleshooting

- **PostgreSQL password authentication failed:** verify the Session pooler username is copied exactly (including `.project-ref`), and URL-encode reserved password characters.
- **Missing Supabase configuration:** check that Docker received the `.env` file and that `STORAGE_BACKEND=supabase`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `SUPABASE_DB_URL` are set.
- **Missing tables or vector extension:** run [`schema.sql`](../supabase/schema.sql) in the correct Supabase project.
- **Port 8000 is already in use:** stop the other process/container or change the left side of the port mapping, for example `-p 8001:8000`, then open `http://localhost:8001`.

Check the current [Supabase plans and limits](https://supabase.com/pricing) before relying on a free project for important data.
