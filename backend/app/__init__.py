from fastapi import FastAPI

from .routers import note, provider, model, config, chat
from .sensei import router as sensei_router  # SENSEI



def create_app(lifespan) -> FastAPI:
    app = FastAPI(title="Sensei (based on BiliNote)",lifespan=lifespan)  # SENSEI
    app.include_router(note.router, prefix="/api")
    app.include_router(provider.router, prefix="/api")
    app.include_router(model.router,prefix="/api")
    app.include_router(config.router,  prefix="/api")
    app.include_router(chat.router, prefix="/api")
    app.include_router(sensei_router.router, prefix="/api")  # SENSEI

    return app
