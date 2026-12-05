"""NFL Safe Parlay Indicator — JSON API + the built web UI (web/dist). Read-only: never trades, never builds combos.

    uv run python api.py        # builds the frontend if needed, then serves http://localhost:8000

Every number comes from the nfl_spi package; this file only serves it.
"""

import os
import subprocess
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"

app = FastAPI(title="NFL Safe Parlay Indicator", docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


if (WEB / "dist").exists():  # mounted last so /api routes win
    app.mount("/", StaticFiles(directory=WEB / "dist", html=True), name="web")


def _build_frontend() -> None:
    """npm install (first run) and build when web/src or index.html is newer than web/dist."""
    index = WEB / "dist" / "index.html"
    if not (WEB / "node_modules").exists():
        subprocess.run(["npm", "install"], cwd=WEB, check=True)
    sources = [*(WEB / "src").rglob("*"), *(WEB / "public").rglob("*"), WEB / "index.html"]
    newest = max(f.stat().st_mtime for f in sources if f.is_file())
    if not index.exists() or index.stat().st_mtime < newest:
        subprocess.run(["npm", "run", "build"], cwd=WEB, check=True)


if __name__ == "__main__":
    import uvicorn

    if "--no-build" not in sys.argv:
        _build_frontend()
    port = int(os.environ.get("PORT", 8000))
    print(f"NFL Safe Parlay Indicator on http://localhost:{port}")
    uvicorn.run("api:app", host="127.0.0.1", port=port)
