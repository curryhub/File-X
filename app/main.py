import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.config import Settings, load_settings
from app.db import connect, init_db


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = load_settings() if settings is None else settings

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        conn = connect(settings.data_dir / "fileops.db")
        init_db(conn)
        conn.close()
        yield

    app = FastAPI(lifespan=lifespan)
    app.state.settings = settings

    from app import auth, files, shares

    app.include_router(auth.router)
    app.include_router(files.router)
    app.include_router(shares.router)
    return app


if __name__ == "__main__":
    s = load_settings()
    uvicorn.run(create_app(s), host=s.host, port=s.port)
