import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, Response

from app.api.health import router as health_router
from app.api.ws_voice import router as ws_voice_router
from app.core.config import get_settings
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
DASHBOARD_PAGE = FRONTEND_DIR / "index.html"
MIC_TEST_PAGE = FRONTEND_DIR / "mic-test.html"


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
    )
    application.include_router(health_router)
    application.include_router(ws_voice_router)

    @application.get("/", include_in_schema=False, response_model=None)
    def dashboard_page() -> Response:
        """Serve the demo Call UI and Latency/Cost dashboard."""
        if DASHBOARD_PAGE.exists():
            return FileResponse(DASHBOARD_PAGE)
        return JSONResponse({"error": "index.html not found"}, status_code=404)

    @application.get("/mic-test", include_in_schema=False, response_model=None)
    def mic_test_page() -> Response:
        """Serve minimal browser mic test page for Phase 1 verification."""
        if MIC_TEST_PAGE.exists():
            return FileResponse(MIC_TEST_PAGE)
        return JSONResponse({"error": "mic-test.html not found"}, status_code=404)

    logger.info("Application initialized (env=%s)", settings.env)
    return application


app = create_app()
