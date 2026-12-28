import structlog
from fastapi import FastAPI

from topicmesh.api import sites


def configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ]
    )


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(title="topicmesh")
    app.include_router(sites.router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
