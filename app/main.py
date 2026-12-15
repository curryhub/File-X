import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.cleanup import cleanup_once
from app.config import Settings, load_settings
from app.db import connect, init_db
from app.security import ensure_csrf_cookie, install_security

logger = logging.getLogger(__name__)


async def _cleanup_loop(settings: Settings) -> None:
    while True:
        await asyncio.sleep(settings.cleanup_interval_seconds)
        try:
            cleanup_once(settings)
        except Exception:
            logger.exception("cleanup failed")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = load_settings() if settings is None else settings

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        conn = connect(settings.data_dir / "file-x.db")
        init_db(conn)
        conn.close()
        task = asyncio.create_task(_cleanup_loop(settings))
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(lifespan=lifespan)
    app.state.settings = settings
    install_security(app)

    from app import admin, auth, files, folders, settings as user_settings, shares

    app.include_router(auth.router)
    app.include_router(files.router)
    app.include_router(folders.router)
    app.include_router(shares.router)
    app.include_router(user_settings.router)
    app.include_router(admin.router)

    dist_dir = Path(__file__).parent / "static" / "dist"

    @app.get("/")
    def index(request: Request):
        index_file = dist_dir / "index.html"
        if not index_file.is_file():
            raise HTTPException(status_code=503, detail="frontend not built")
        response = FileResponse(index_file)
        ensure_csrf_cookie(request, response)
        return response

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    app.mount("/static", StaticFiles(directory=dist_dir, check_dir=False), name="static")
    return app


if __name__ == "__main__":
    s = load_settings()
    uvicorn.run(create_app(s), host=s.host, port=s.port)
