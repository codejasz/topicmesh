import structlog
from fastapi import FastAPI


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

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
