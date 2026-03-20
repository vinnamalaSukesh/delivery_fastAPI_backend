from fastapi import FastAPI, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .database import init_db
from .router import router
from redis.asyncio import Redis
import httpx
from contextlib import asynccontextmanager
from .services.seeders import seed_super_admin
from .services.celery_worker import send_welcome_email_task

# import firebase_admin
# from firebase_admin import credentials, db, initialize_app
import time
import os
from .utils import translator
from typing import Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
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
    app.state.redis = Redis(host=settings.redis_host, port=settings.redis_port, decode_responses=True)
    app.state.http_client = httpx.AsyncClient()
    await init_db()
    await seed_super_admin()
    print("Application startup: Redis and HTTP client and Database initialized.")
    try:
        yield
    finally:
        await app.state.redis.close()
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

@app.get('/test-mailhog')
async def test_mailhog():
    send_welcome_email_task.delay('sukesh@example.com', 'Sukesh')
    return {"message": "Welcome to the FastAPI application!"}