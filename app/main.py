"""FastAPI 会话接口，使用官方存储和 Vercel AI 流协议。"""

import asyncio
from contextlib import asynccontextmanager

import logfire
from dbos import DBOS
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from httpx2 import AsyncHTTPTransport
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.main import create_agent
from app.auth import Authentication, create_initial_user
from app.chat.retention import clean_workflow_history
from app.chat.workflows import Replies
from app.db.travel import TravelStore
from app.routes import auth, chat, conversations, maps
from app.settings import Settings


def create_app() -> FastAPI:
    settings = Settings()

    store = TravelStore(settings.database_url.get_secret_value())
    DBOS(
        config={
            "name": "afield",
            "system_database_url": (
                settings.dbos_database_url or settings.database_url
            ).get_secret_value(),
            "enable_otlp": bool(settings.logfire_token.get_secret_value()),
        }
    )
    agent = create_agent(settings, store)
    replies = Replies(agent=agent, store=store, settings=settings)

    @asynccontextmanager
    async def lifespan(api: FastAPI):
        async with store, AsyncHTTPTransport() as amap_transport:
            async with AsyncSession(store.engine) as session, session.begin():
                await create_initial_user(
                    session,
                    settings.initial_username,
                    settings.initial_password.get_secret_value(),
                )
            DBOS.launch()
            await asyncio.to_thread(
                DBOS.apply_schedules,
                [
                    {
                        "schedule_name": "workflow-history-retention",
                        "workflow_fn": clean_workflow_history,
                        "schedule": "0 * * * *",
                        "context": settings.dbos_retention_days,
                    }
                ],
            )
            await DBOS.register_queue_async(
                "conversations",
                global_concurrency=settings.max_concurrent_runs,
                polling_interval_sec=0.1,
            )
            api.state.replies = replies
            api.state.store = store
            api.state.amap_transport = amap_transport
            try:
                yield
            finally:
                await asyncio.to_thread(DBOS.destroy)

    api = FastAPI(title="出走 Afield", lifespan=lifespan)
    api.state.settings = settings
    api.state.auth = Authentication(settings)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
        expose_headers=["x-vercel-ai-ui-message-stream"],
    )

    if token := settings.logfire_token.get_secret_value():
        telemetry = logfire.configure(
            local=True,
            token=token,
            send_to_logfire=True,
            service_name="afield",
            environment=settings.logfire_environment,
            console=False,
        )
        telemetry.instrument_pydantic_ai(
            include_content=settings.logfire_include_content,
            include_binary_content=False,
        )
        telemetry.instrument_fastapi(
            api,
            capture_headers=False,
            request_attributes_mapper=lambda request, attributes: None,
            excluded_urls=r"/api/health$|/assets/.*",
        )

    @api.get("/api/health")
    async def health():
        return {"status": "ok"}

    api.include_router(auth.router)
    api.include_router(conversations.router)
    api.include_router(chat.router)
    api.include_router(maps.router)

    return api
