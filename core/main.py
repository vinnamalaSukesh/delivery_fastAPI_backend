from fastapi import FastAPI, Header
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .database import init_db, close_db
from .services.vectorDB import init_vector_db, close_vector_db
from .router import router
import httpx
from contextlib import asynccontextmanager
from .services.seeders import seed_super_admin
from .services.celery_worker import send_welcome_email_task
import json
import logging
import firebase_admin
from firebase_admin import credentials as firebase_credentials
from typing import Optional
from .common.models.globals import Config, ServerLocation
from .services.redis_service import get_redis_service
from .services.celery_service import get_celery_service
from .services.llm_service import get_llm_service
from .services.email_service import get_email_service
from .services.celery_worker import celery_app

logger = logging.getLogger(__name__)

def get_lang(accept_language: Optional[str] = Header(None)):
    if not accept_language:
        return "ar"
    return accept_language.split(",")[0][:2]

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient()

    # 1. Initialize DB FIRST so we can query the Config model - the only required connection,
    # every other service below is optional and must not block startup if it's unreachable
    # or unconfigured (e.g. no local Qdrant/Redis running, or an admin panel config that
    # doesn't validate yet).
    await init_db()

    # Chatbot (LLM + Qdrant) is switched off in production until the server has more RAM
    app.state.chatbot_enabled = not settings.is_production

    # 1b. Initialize Qdrant vector DB - optional
    if app.state.chatbot_enabled:
        try:
            await init_vector_db()
            print("✅ Qdrant vector DB initialized")
        except Exception as e:
            print(f"⚠️  Qdrant vector DB not available, skipping: {e}")
    else:
        print("⏸️  Chatbot disabled in production, skipping Qdrant")

    # 2. Fetch the latest configuration from the database dynamically
    config = await Config.get_instance()

    # 3. Initialize Redis via the dynamic service (Docker or external cloud) - optional
    app.state.redis = None
    try:
        redis_service = get_redis_service(config)
        app.state.redis = redis_service.create_client()
        location = "external cloud" if config.redis_location == ServerLocation.EXTERNAL else "Docker/env"
        print(f"✅ Redis initialized via {location} ({redis_service.get_url()})")
    except Exception as e:
        print(f"⚠️  Redis not available, skipping: {e}")

    # 4. Reconfigure Celery producer to use the correct broker (Docker or external cloud) - optional
    try:
        celery_service = get_celery_service(config)
        celery_service.apply_to_app(celery_app)
        location = "external cloud" if config.celery_location == ServerLocation.EXTERNAL else "Docker/env"
        print(f"✅ Celery broker configured via {location}")
    except Exception as e:
        print(f"⚠️  Celery broker not available, skipping: {e}")

    # 5. Initialize LLM/vision models via the dynamic service (Docker/local or hosted provider) - optional
    app.state.text_model = None
    app.state.image_model = None
    if app.state.chatbot_enabled:
        try:
            llm_service = get_llm_service(config)
            app.state.text_model = llm_service.create_text_model()
            app.state.image_model = llm_service.create_image_model()
            location = f"external ({config.llm_provider.value})" if config.llm_location == ServerLocation.EXTERNAL else "Docker/local"
            print(f"✅ LLM models initialized via {location}")
        except Exception as e:
            print(f"⚠️  LLM models not available, skipping: {e}")
    else:
        print("⏸️  Chatbot disabled in production, skipping LLM models")

    # 5b. Email service - no safe zero-config default exists (unlike Ollama/Minio for LLM/storage),
    # so a fresh install with no provider configured yet must still boot cleanly. Optional.
    app.state.email_service = None
    try:
        app.state.email_service = get_email_service(config)
        print(f"✅ Email service initialized via {config.email_provider.value}")
    except Exception as e:
        print(f"⚠️  Email service not configured yet, skipping: {e}")

    # 6. Initialize Firebase Admin SDK - used to mint custom auth tokens and to
    # write/clean up Realtime DB nodes for delivery offers + live tracking. Optional.
    app.state.firebase_app = None
    try:
        if config.firebase_enabled and config.firebase_service_account_json and config.firebase_database_url:
            cred = firebase_credentials.Certificate(json.loads(config.firebase_service_account_json))
            app.state.firebase_app = firebase_admin.initialize_app(
                cred, {"databaseURL": config.firebase_database_url}, name="delivery"
            )
            print("✅ Firebase Admin initialized")
        else:
            print("⚠️  Firebase not configured yet, skipping")
    except Exception as e:
        print(f"⚠️  Firebase not available, skipping: {e}")

    try:
        await seed_super_admin()
    except Exception as e:
        print(f"⚠️  Failed to seed super admin: {e}")

    try:
        yield
    finally:
        # Close each resource independently so one failure can't skip the rest
        closers = [
            ("Redis", app.state.redis.aclose if app.state.redis else None),
            ("Qdrant", close_vector_db),
            ("MongoDB", close_db),
            ("HTTP client", app.state.http_client.aclose),
        ]
        for name, closer in closers:
            if closer is None:
                continue
            try:
                await closer()
            except Exception as e:
                print(f"⚠️  Failed to close {name}: {e}")

        if app.state.firebase_app:
            try:
                firebase_admin.delete_app(app.state.firebase_app)
            except Exception as e:
                print(f"⚠️  Failed to close Firebase: {e}")
        print("Application shutdown: all resources closed.")

app = FastAPI(lifespan=lifespan)
app.include_router(router)

app.add_middleware(
    CORSMiddleware, 
    allow_origins=settings.allow_origins, 
    allow_credentials=settings.allow_credentials, 
    allow_methods=settings.allow_methods, 
    allow_headers=["*"]
    )

counter = 0

@app.get('/')
async def welcome():
    return {"message": "Welcome to the FastAPI application!"}

class TestEmailPayload(BaseModel):
    to: str
    name: str = "there"

@app.post('/test-email')
async def test_email(payload: TestEmailPayload):
    send_welcome_email_task.delay(payload.to, payload.name)
    return {"message": "Test email task queued successfully!"}