from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_keys, auth, metrics, tickets, users, webhooks
from app.api.health import router as health_router
from app.config import get_settings
from app.errors import install_error_handlers
from app.logging import RequestIDMiddleware, setup_logging
from app.security import BodySizeLimitMiddleware, SecurityHeadersMiddleware

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)

    app = FastAPI(
        title="TriageDesk API",
        version="0.1.0",
        description="Support ticket triage service",
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    install_error_handlers(app)

    app.include_router(health_router)
    app.include_router(metrics.prometheus_router)
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(users.router, prefix=API_PREFIX)
    app.include_router(api_keys.router, prefix=API_PREFIX)
    app.include_router(tickets.router, prefix=API_PREFIX)
    app.include_router(webhooks.router, prefix=API_PREFIX)
    app.include_router(metrics.router, prefix=API_PREFIX)

    return app


app = create_app()
