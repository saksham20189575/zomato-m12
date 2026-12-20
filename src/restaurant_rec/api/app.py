"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from restaurant_rec import __version__
from restaurant_rec.api.routes import router
from restaurant_rec.config import Settings, get_settings
from restaurant_rec.data.store import RestaurantStore
from restaurant_rec.engine.llm_client import ChatCompleter

logger = logging.getLogger(__name__)


def resolve_ui_dir() -> Path | None:
    """Locate ``ui/`` containing ``index.html``.

    Order: ``UI_DIR`` (set by Vercel ``index.py``), cwd, then repo root inferred
    from this file when running from a ``src/`` checkout.
    """
    candidates: list[Path] = []
    env_ui = os.environ.get("UI_DIR", "").strip()
    if env_ui:
        candidates.append(Path(env_ui))
    candidates.append(Path.cwd() / "ui")
    # src/restaurant_rec/api/app.py → parents[3] == repo root
    try:
        candidates.append(Path(__file__).resolve().parents[3] / "ui")
    except IndexError:
        pass
    seen: set[Path] = set()
    for path in candidates:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if (resolved / "index.html").is_file():
            return resolved
    return None


def create_app(
    *,
    settings: Settings | None = None,
    store: RestaurantStore | None = None,
    llm_client: ChatCompleter | None = None,
) -> FastAPI:
    """Build the FastAPI app.

    Pass ``store`` / ``llm_client`` to inject fakes in tests. When ``store`` is
    omitted, the processed Parquet is loaded at startup (fail-fast if missing).
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        cfg: Settings = app.state.settings
        if getattr(app.state, "store", None) is None:
            try:
                app.state.store = RestaurantStore.from_settings(cfg)
            except FileNotFoundError as exc:
                logger.error("Processed restaurant store missing: %s", exc)
                raise RuntimeError(
                    f"Processed restaurant store missing at {cfg.data_path}. "
                    "Run: python -m restaurant_rec.data.ingest"
                ) from exc
            except Exception as exc:
                logger.error("Failed to load restaurant store: %s", exc)
                raise RuntimeError(
                    f"Failed to load restaurant store from {cfg.data_path}: {exc}"
                ) from exc
        logger.info(
            "Restaurant store ready (%s rows) from %s",
            len(app.state.store),
            cfg.data_path,
        )
        yield

    application = FastAPI(
        title="Restaurant Recommendation API",
        description="Zomato-inspired recommendations with Groq ranking/explanations.",
        version=__version__,
        lifespan=lifespan,
    )
    application.state.settings = settings or get_settings()
    if store is not None:
        application.state.store = store
    if llm_client is not None:
        application.state.llm_client = llm_client

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(router)

    ui_dir = resolve_ui_dir()
    if ui_dir is not None:
        index_path = ui_dir / "index.html"

        @application.get("/", include_in_schema=False)
        def serve_ui() -> FileResponse:
            return FileResponse(index_path)

        application.mount(
            "/ui-static",
            StaticFiles(directory=str(ui_dir)),
            name="ui-static",
        )
        logger.info("PlateMind UI mounted from %s", ui_dir)
    else:
        logger.warning("PlateMind UI not found (expected ui/index.html)")

    return application


app: Any = create_app()
