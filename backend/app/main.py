import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, Response

from app.agent.dialog_engine import BookingDialogEngine
from app.api.health import router as health_router
from app.api.routes_appointments import router as appointments_router
from app.api.routes_calls import router as calls_router
from app.api.routes_proposals import router as proposals_router
from app.api.ws_voice import router as ws_voice_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.seed import seed_booking_store
from app.db.store import BookingStore, InMemoryBookingStore, create_booking_store
from app.tools.booking import BookingToolset
from app.tools.faq import FAQKnowledgeBase
from app.tools.handoff import HandoffManager
from app.tools.mcp_server import MCPToolClient, build_mcp_server
from app.tools.sandbox import MockSandboxSuite

logger = logging.getLogger(__name__)
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
DASHBOARD_PAGE = FRONTEND_DIR / "index.html"
MIC_TEST_PAGE = FRONTEND_DIR / "mic-test.html"


def _attach_booking_runtime(
    application: FastAPI,
    store: BookingStore,
) -> None:
    """Attach store, sandbox, MCP server, and BookingDialogEngine onto `app.state`."""
    sandbox = MockSandboxSuite()
    booking_tools = BookingToolset(store, sandbox)
    faq_kb = FAQKnowledgeBase()
    handoff_mgr = HandoffManager(store)
    mcp_server = build_mcp_server(booking_tools, faq_kb, handoff_mgr)
    mcp_client = MCPToolClient(mcp_server)

    application.state.booking_store = store
    application.state.sandbox = sandbox
    application.state.faq_kb = faq_kb
    application.state.mcp_server = mcp_server
    application.state.mcp_client = mcp_client
    application.state.dialog_engine = BookingDialogEngine(
        store=store,
        mcp_client=mcp_client,
        booking_tools=booking_tools,
    )


def _seed_memory_store_sync(store: InMemoryBookingStore) -> None:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(seed_booking_store(store))
        return
    # If already inside an active event loop, schedule seeding safely
    asyncio.create_task(seed_booking_store(store))


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        live_store = await create_booking_store(settings, allow_memory_fallback=True)
        await seed_booking_store(live_store)
        _attach_booking_runtime(app, live_store)
        yield

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    # Pre-attach a seeded in-memory store so non-lifespan TestClient calls work cleanly
    default_store = InMemoryBookingStore()
    _seed_memory_store_sync(default_store)
    _attach_booking_runtime(application, default_store)

    application.include_router(health_router)
    application.include_router(appointments_router)
    application.include_router(calls_router)
    application.include_router(proposals_router)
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
