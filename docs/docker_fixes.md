# Docker Issues & Fixes

## 1. `requirements.txt` blocked by `.dockerignore`
- **Issue**: `.dockerignore` had `*.txt` wildcard — excluded `requirements.txt` from build context.
- **Fix**: Replaced `*.txt` with explicit filenames (`plan*.txt`, `final_plan.txt`, `further_scope.txt`).

## 2. `torch` install hanging (3000+ seconds)
- **Issue**: `torch>=2.3.0` pulls the full CUDA build (~2GB) inside Docker with no progress output.
- **Fix**: Pre-install torch CPU-only wheel in Dockerfile before `requirements.txt`:
  ```dockerfile
  RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
      && pip install --no-cache-dir -r requirements.txt
  ```

## 3. Invalid requirement `torch>=2.3.0+cpu`
- **Issue**: Added `+cpu` local version label to `requirements.txt` — pip rejects `>=` with local labels.
- **Fix**: Reverted to `torch>=2.3.0` in `requirements.txt` (CPU handled in Dockerfile only).

## 4. WSL2 memory causing Docker engine crashes
- **Issue**: WSL2 backend has no memory cap by default — Docker engine crashed silently mid-build.
- **Fix**: Created `C:\Users\HEMA HARSHINI\.wslconfig`:
  ```ini
  [wsl2]
  memory=4GB
  processors=2
  swap=2GB
  ```

## 5. `ModuleNotFoundError: No module named 'ingest'`
- **Issue**: Dockerfile CMD ran uvicorn as `app.api:app` from `/app`, but `api.py` imports `ingest` as a bare module (not a package).
- **Fix**: Changed `WORKDIR` to `/app/app` and CMD to `uvicorn api:app ...`.

## 6. `405 Method Not Allowed` on `/api/ingest/upload`
- **Issue**: `StaticFiles(html=True)` mounted at `/` intercepts all methods including POST, blocking upload route.
- **Fix**: Replaced `StaticFiles` mount with explicit `/assets` mount + GET-only catch-all for SPA:
  ```python
  app.mount("/assets", StaticFiles(directory=str(WEB_DIST / "assets")), name="assets")

  @app.get("/{full_path:path}", include_in_schema=False)
  def serve_spa(full_path: str):
      if full_path.startswith("api/"):
          raise HTTPException(404)
      file = WEB_DIST / full_path
      if file.is_file():
          return FileResponse(file)
      return FileResponse(WEB_DIST / "index.html")
  ```

## 7. Frontend calling `/api/...` but FastAPI routes had no `/api` prefix
- **Issue**: Vite dev proxy rewrites `/api` → `localhost:8000` in dev, but in Docker there's no proxy — frontend hits `/api/query` etc. directly, which didn't exist.
- **Fix**: Added `/api` prefix to all FastAPI routes (`/api/query`, `/api/ingest/upload`, `/api/library/summaries`, `/api/evals/results`, `/api/evals/results/latest`).
