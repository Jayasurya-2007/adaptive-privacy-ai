from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.database.session import init_db
from app.routes import auth, chat, dashboard, documents, evaluation, privacy, security

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Adaptive Privacy-Aware AI Assistant for Personal Documents Using Local Intelligence and Dynamic Data Protection",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(privacy.router)
app.include_router(chat.router)
app.include_router(dashboard.router)
app.include_router(security.router)
app.include_router(evaluation.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": settings.app_name,
        "local_only": True,
    }
