"""
Pytest configuration and fixtures for testing.
This file contains all shared fixtures that can be used across all test files.
"""

import pytest
import asyncio
from typing import AsyncGenerator, Generator
from httpx import AsyncClient, ASGITransport
from beanie import init_beanie
from motor.motor_asyncio import AsyncIOMotorClient
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import sys
import os

# Add parent directory to path to import core modules
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.main import app
from core.database import MODELS
from core.config import settings
from core.services.jwt import create_access_token
from core.common.models.auth import User, Role, Region


# ==================== PYTEST CONFIGURATION ====================

@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# ==================== DATABASE FIXTURES ====================

@pytest.fixture(scope="function")
async def test_db():
    """
    Create a test database connection for each test function.
    This ensures each test has a clean database state.
    """
    # Use a separate test database
    test_db_name = f"{settings.database_name}_test"
    
    client = AsyncIOMotorClient(settings.database_url)
    
    # Initialize Beanie with test database
    await init_beanie(
        database=client[test_db_name],
        document_models=MODELS
    )
    
    yield client[test_db_name]
    
    # Cleanup: Drop all collections after each test
    for collection_name in await client[test_db_name].list_collection_names():
        await client[test_db_name][collection_name].drop()
    
    client.close()


# ==================== HTTP CLIENT FIXTURES ====================

@pytest.fixture
async def client(test_db) -> AsyncGenerator[AsyncClient, None]:
    """
    Create an async HTTP client for testing FastAPI endpoints.
    This client simulates HTTP requests to your API.
    """
    # Mock Redis and HTTP client in app state
    app.state.redis = AsyncMock()
    app.state.http_client = AsyncMock()
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# ==================== USER FIXTURES ====================

@pytest.fixture
async def test_customer(test_db) -> User:
    """Create a test customer user."""
    user = User(
        name="Test Customer",
        email="customer@test.com",
        phone="+1234567890",
        hashed_password="$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyB9z5L5cY3u",  # "password123"
        roles=[Role.CUSTOMER],
        is_active=True,
        created_at=datetime.now(timezone.utc)
    )
    await user.insert()
    return user


@pytest.fixture
async def test_admin(test_db) -> User:
    """Create a test admin user."""
    user = User(
        name="Test Admin",
        email="admin@test.com",
        phone="+1234567891",
        hashed_password="$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyB9z5L5cY3u",  # "password123"
        roles=[Role.ADMIN, Role.CUSTOMER],
        is_active=True,
        created_at=datetime.now(timezone.utc)
    )
    await user.insert()
    return user


@pytest.fixture
async def test_seller(test_db) -> User:
    """Create a test seller user."""
    user = User(
        name="Test Seller",
        email="seller@test.com",
        phone="+1234567892",
        hashed_password="$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyB9z5L5cY3u",  # "password123"
        roles=[Role.SELLER, Role.CUSTOMER],
        is_active=True,
        created_at=datetime.now(timezone.utc)
    )
    await user.insert()
    return user


@pytest.fixture
async def test_region(test_db) -> Region:
    """Create a test region."""
    region = Region(
        name="Test Region",
        code="TEST01",
        h3_indices=["891f1d4a9ffffff", "891f1d4a9ffffff"],
        resolution=9,
        is_active=True,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )
    await region.insert()
    return region


# ==================== AUTHENTICATION FIXTURES ====================

@pytest.fixture
def customer_token(test_customer: User) -> str:
    """Generate JWT token for test customer."""
    return create_access_token(
        data={"sub": str(test_customer.id), "role": "customer"}
    )


@pytest.fixture
def admin_token(test_admin: User) -> str:
    """Generate JWT token for test admin."""
    return create_access_token(
        data={"sub": str(test_admin.id), "role": "admin"}
    )


@pytest.fixture
def seller_token(test_seller: User) -> str:
    """Generate JWT token for test seller."""
    return create_access_token(
        data={"sub": str(test_seller.id), "role": "seller"}
    )


@pytest.fixture
def auth_headers_customer(customer_token: str) -> dict:
    """Create authorization headers for customer."""
    return {"Authorization": f"Bearer {customer_token}"}


@pytest.fixture
def auth_headers_admin(admin_token: str) -> dict:
    """Create authorization headers for admin."""
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def auth_headers_seller(seller_token: str) -> dict:
    """Create authorization headers for seller."""
    return {"Authorization": f"Bearer {seller_token}"}


# ==================== MOCK SERVICES ====================

@pytest.fixture
def mock_redis():
    """Mock Redis client for testing."""
    mock = AsyncMock()
    mock.get.return_value = None
    mock.set.return_value = True
    mock.delete.return_value = True
    return mock


@pytest.fixture
def mock_twilio():
    """Mock Twilio client for SMS testing."""
    mock = MagicMock()
    mock.messages.create.return_value = MagicMock(sid="SM123456")
    return mock


@pytest.fixture
def mock_celery():
    """Mock Celery tasks for testing."""
    mock = AsyncMock()
    mock.delay.return_value = None
    return mock
