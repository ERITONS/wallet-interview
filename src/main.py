from fastapi import FastAPI

from src.auth.router import router as auth_router
from src.database import Base, engine
from src.gateway.webhook_handler import router as webhook_router
from src.wallet.router import router as wallet_router
from src.agent.router import router as agent_router
from src.auth import models as _auth_models  # noqa: F401
from src.wallet import models as _wallet_models  # noqa: F401


def create_app() -> FastAPI:
    app = FastAPI(
        title="Digital Wallet API",
        version="0.1.0",
        description="Digital Wallet with payment gateway integration and AI insights agent.",
    )

    app.include_router(auth_router, prefix="/auth", tags=["auth"])
    app.include_router(wallet_router, tags=["wallet"])
    app.include_router(webhook_router, tags=["webhooks"])
    app.include_router(agent_router, prefix="/agent", tags=["agent"])

    @app.on_event("startup")
    async def create_schema() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    return app


app = create_app()
