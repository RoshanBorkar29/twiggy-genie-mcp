from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, engine
from app.routers.auth_router import router as auth_router
from app.routers.eval_router import router as eval_router
from app.routers.commerce_router import router as commerce_router
from app.routers.chat_router import router as chat_router
from app.mcp_server.server import mcp,mcp_http_app


settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create database tables on startup and dispose the engine on shutdown."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with mcp.session_manager.run():

        yield
    await engine.dispose()


app = FastAPI(
    title="Twiggy Genie",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(eval_router)
app.include_router(commerce_router)
app.include_router(chat_router)
app.mount("/mcp", mcp_http_app)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Liveness check endpoint."""
    return {"status": "ok"}