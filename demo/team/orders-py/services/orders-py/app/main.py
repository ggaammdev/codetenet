"""The orders service: creates, prices and tracks customer orders."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import orders
from app.errors import DomainError, NotFound, UpstreamError
from app.middleware.request_id import RequestIdMiddleware
from app.settings import get_settings

logger = logging.getLogger(__name__)

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure_logging(level: str) -> None:
    """Send every log record to standard error in one line each."""
    logging.basicConfig(level=level, format=LOG_FORMAT)
    logging.getLogger("httpx").setLevel(logging.WARNING)


def create_app() -> FastAPI:
    """Build the application with its routers and error handlers."""
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="orders", version="1.4.0")
    app.add_middleware(RequestIdMiddleware)
    app.include_router(orders.router)

    @app.exception_handler(NotFound)
    async def handle_not_found(request: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": str(exc)})

    @app.exception_handler(DomainError)
    async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
        logger.warning("request rejected", extra={"path": request.url.path}, exc_info=exc)
        return JSONResponse(status_code=409, content={"error": str(exc)})

    @app.exception_handler(UpstreamError)
    async def handle_upstream_error(request: Request, exc: UpstreamError) -> JSONResponse:
        logger.error("upstream call failed", extra={"path": request.url.path}, exc_info=exc)
        return JSONResponse(status_code=502, content={"error": "a dependency is unavailable"})

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
