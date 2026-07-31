from fastapi import FastAPI, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .config import settings
from .database import init_db
from .router import router
import httpx
from contextlib import asynccontextmanager
from .services.seeders import seed_super_admin
from .services.celery_worker import send_welcome_email_task

# import firebase_admin
# from firebase_admin import credentials, db, initialize_app
import time
import os
from pathlib import Path
from .utils import translator
from typing import Optional
from .common.models.globals import Config, ServerLocation
from .services.redis_service import get_redis_service
from .services.celery_service import get_celery_service
from .services.celery_worker import celery_app
from .services.vector_db_service import get_vector_db_service
from .services.llm_service import get_llm_service, DEFAULT_GROQ_MODEL, GROQ_BASE_URL
from .agent.services.embedding_model import get_embedding_model
from langchain_openai import ChatOpenAI

# BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# key_path = os.path.join(BASE_DIR, "firebase_key.json")
# cred = credentials.Certificate(key_path)
# initialize_app(cred, {
#     'databaseURL': 'https://delivery-220d5-default-rtdb.asia-southeast1.firebasedatabase.app/'
# })

def get_lang(accept_language: Optional[str] = Header(None)):
    if not accept_language:
        return "ar"
    return accept_language.split(",")[0][:2]

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient()

    # 1. Initialize DB FIRST so we can query the Config model
    await init_db()

    # 2. Fetch the latest configuration from the database dynamically
    config = await Config.get_instance()

    # 3. Initialize Redis via the dynamic service (Docker or external cloud)
    redis_service = get_redis_service(config)
    app.state.redis = redis_service.create_client()
    location = "external cloud" if config.redis_location == ServerLocation.EXTERNAL else "Docker/env"
    print(f"✅ Redis initialized via {location} ({redis_service.get_url()})")

    # 4. Reconfigure Celery producer to use the correct broker (Docker or external cloud)
    celery_service = get_celery_service(config)
    celery_service.apply_to_app(celery_app)
    location = "external cloud" if config.celery_location == ServerLocation.EXTERNAL else "Docker/env"
    print(f"✅ Celery broker configured via {location}")

    # 5. Initialize the vector DB (Qdrant) via the dynamic service (Docker or external cloud)
    vector_db_service = get_vector_db_service(config)
    app.state.vector_db = vector_db_service.create_client()
    location = "external cloud" if config.vector_db_location == ServerLocation.EXTERNAL else "Docker/env"
    print(f"✅ Vector DB initialized via {location} ({vector_db_service.get_url()})")

    # 6. Initialise the LLM client (Gemini primary, Groq fallback) used for every agentic operation
    app.state.llm = get_llm_service()
    print("✅ LLM (Gemini primary, Groq fallback) client initialized")

    # 7. Initialise the LangChain chat model (Groq) used by every LangGraph agent
    app.state.chat_model = ChatOpenAI(
        model=DEFAULT_GROQ_MODEL,
        api_key=settings.groq_api_key,
        base_url=GROQ_BASE_URL,
    )
    print("✅ LangChain chat model (Groq) initialized")

    # 8. Load the query-time embedding model used for menu-item semantic search
    app.state.embedding_model = get_embedding_model()
    print("✅ Query-time embedding model (bge-small-en-v1.5) loaded")

    await seed_super_admin()
    try:
        yield
    finally:
        await app.state.redis.close()
        await app.state.vector_db.close()
        await app.state.llm.close()
        await app.state.http_client.aclose()
        print("Application shutdown: Redis and HTTP client closed.")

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

@app.get('/test-email')
async def test_email():
    send_welcome_email_task.delay('sukesh@example.com', 'Sukesh')
    return {"message": "Test email task queued successfully!"}