import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.cleanup import cleanup_once
from app.config import Settings, load_settings
from app.db import connect, init_db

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
        conn = connect(settings.data_dir / "fileops.db")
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

    from app import auth, files, shares

    app.include_router(auth.router)
    app.include_router(files.router)
    app.include_router(shares.router)

    static_dir = Path(__file__).parent / "static"

    @app.get("/")
    def index():
        return FileResponse(static_dir / "index.html")

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    app.mount("/static", StaticFiles(directory=static_dir), name="static")
    return app


if __name__ == "__main__":
    s = load_settings()
    uvicorn.run(create_app(s), host=s.host, port=s.port)
