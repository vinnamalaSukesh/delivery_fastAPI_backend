# 🧪 Automation Testing Guide

This guide will help you understand and write automated tests for the delivery project.

## 📚 Table of Contents

1. [Getting Started](#getting-started)
2. [Project Structure](#project-structure)
3. [Running Tests](#running-tests)
4. [Writing Tests](#writing-tests)
5. [Best Practices](#best-practices)
6. [Common Patterns](#common-patterns)
7. [Troubleshooting](#troubleshooting)

---

## 🚀 Getting Started

### Prerequisites

Ensure you have all testing dependencies installed:

```bash
# Install dependencies (if not already installed)
pip install -r requirements.txt

# Or with uv
uv pip install -e .
```

### Key Testing Libraries

- **pytest**: Main testing framework
- **pytest-asyncio**: For testing async functions
- **pytest-cov**: For code coverage reports
- **httpx**: For testing FastAPI endpoints
- **beanie**: MongoDB ODM for database operations

---

## 📁 Project Structure

```
tests/
├── conftest.py                    # Pytest configuration & shared fixtures
├── db.py                          # Database utility functions
├── factories.py                   # Test data factories
├── auth/
│   └── test_auth_endpoints.py    # Authentication tests
└── test_factories_and_utilities.py # Example tests
```

### File Descriptions

- **conftest.py**: Contains all shared fixtures (test database, test client, mock users, etc.)
- **db.py**: Helper functions for database operations in tests
- **factories.py**: Factory classes to easily create test data
- **test_*.py**: Actual test files

---

## ▶️ Running Tests

### Run All Tests

```bash
pytest
```

### Run Specific Test File

```bash
pytest tests/auth/test_auth_endpoints.py
```

### Run Specific Test Class

```bash
pytest tests/auth/test_auth_endpoints.py::TestUpdateCustomerInfo
```

### Run Specific Test Function

```bash
pytest tests/auth/test_auth_endpoints.py::TestUpdateCustomerInfo::test_update_customer_name_success
```

### Run Tests with Markers

```bash
# Run only fast tests (exclude slow ones)
pytest -m "not slow"

# Run only API tests
pytest -m api

# Run only auth-related tests
pytest -m auth
```

### Run Tests with Coverage

```bash
# Run tests and show coverage in terminal
pytest --cov=core --cov-report=term-missing

# Generate HTML coverage report
pytest --cov=core --cov-report=html

# Then open htmlcov/index.html in your browser
```

### Useful Pytest Options

```bash
# Show print statements during tests
pytest -s

# Show verbose output
pytest -v

# Stop at first failure
pytest -x

# Run last failed tests only
pytest --lf

# Show slowest 10 tests
pytest --durations=10
```

---

## ✍️ Writing Tests

### Basic Test Structure

```python
import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
class TestMyFeature:
    """Test suite for my feature."""
    
    async def test_something(self, client: AsyncClient, test_db):
        """Test description of what you're testing."""
        # Arrange - Set up test data
        user = await UserFactory.create_customer()
        
        # Act - Perform the action
        response = await client.get(f"/api/users/{user.id}")
        
        # Assert - Check the results
        assert response.status_code == 200
        assert response.json()["name"] == user.name
```

### Using Fixtures

Fixtures are reusable pieces of code that set up test conditions. They're defined in `conftest.py`.

```python
async def test_with_fixtures(
    self,
    client: AsyncClient,      # HTTP client for API calls
    test_db,                  # Clean test database
    test_customer: User,      # Pre-created customer user
    customer_token: str,      # JWT token for customer
    auth_headers_customer: dict  # Authorization headers
):
    """Example using multiple fixtures."""
    response = await client.get(
        "/api/profile",
        headers=auth_headers_customer
    )
    assert response.status_code == 200
```

### Available Fixtures

- `client`: AsyncClient for making HTTP requests
- `test_db`: Clean database for each test
- `test_customer`: Pre-created customer user
- `test_admin`: Pre-created admin user
- `test_seller`: Pre-created seller user
- `test_region`: Pre-created region
- `customer_token`: JWT token for customer
- `admin_token`: JWT token for admin
- `seller_token`: JWT token for seller
- `auth_headers_customer`: Authorization headers for customer
- `auth_headers_admin`: Authorization headers for admin
- `auth_headers_seller`: Authorization headers for seller
- `mock_redis`: Mocked Redis client
- `mock_twilio`: Mocked Twilio client
- `mock_celery`: Mocked Celery tasks

### Using Factories

Factories help you create test data easily:

```python
from tests.factories import UserFactory, RegionFactory, AddressFactory

async def test_with_factories(self, test_db):
    """Example using factories."""
    # Create a single user
    user = await UserFactory.create_customer(
        name="John Doe",
        email="john@example.com"
    )
    
    # Create multiple users
    users = await UserFactory.create_batch(count=10, role=Role.CUSTOMER)
    
    # Create different user types
    admin = await UserFactory.create_admin()
    seller = await UserFactory.create_seller()
    
    # Create related data
    address = await AddressFactory.create_address(
        user_id=user.id,
        label="Home"
    )
```

### Using Database Utilities

```python
from tests.db import (
    create_document,
    count_documents,
    get_or_create,
    update_document,
    clear_collection
)

async def test_with_db_utils(self, test_db):
    """Example using database utilities."""
    # Count documents
    user_count = await count_documents(User, is_active=True)
    
    # Get or create
    user, created = await get_or_create(
        User,
        defaults={"name": "John", "phone": "+123"},
        email="john@test.com"
    )
    
    # Update document
    updated_user = await update_document(user, name="Jane")
    
    # Clear collection
    deleted = await clear_collection(User)
```

---

## ✅ Best Practices

### 1. Follow AAA Pattern (Arrange, Act, Assert)

```python
async def test_example(self):
    # Arrange - Set up test data and conditions
    user = await UserFactory.create_customer()
    
    # Act - Perform the action being tested
    result = await some_function(user.id)
    
    # Assert - Verify the expected outcome
    assert result is not None
```

### 2. Use Descriptive Test Names

```python
# Good ✅
async def test_user_cannot_update_other_users_profile(self):
    pass

# Bad ❌
async def test_update(self):
    pass
```

### 3. Test One Thing Per Test

Each test should verify one specific behavior.

```python
# Good ✅
async def test_user_creation_with_valid_data(self):
    # Test only user creation success

async def test_user_creation_with_duplicate_email_fails(self):
    # Test only duplicate email error

# Bad ❌
async def test_user_operations(self):
    # Test creation, update, delete all in one
```

### 4. Use Markers to Organize Tests

```python
@pytest.mark.slow
@pytest.mark.integration
async def test_large_batch_operation(self):
    """This test takes a long time."""
    pass

@pytest.mark.auth
async def test_login(self):
    """Authentication related test."""
    pass
```

### 5. Mock External Services

Always mock external services (SMS, email, payment gateways):

```python
from unittest.mock import patch, AsyncMock

@patch('core.services.otp.send_sms')
async def test_send_otp(self, mock_send_sms: AsyncMock, client):
    mock_send_sms.return_value = True
    
    response = await client.post("/api/auth/send-otp", json={
        "phone_number": "+1234567890"
    })
    
    assert response.status_code == 200
    mock_send_sms.assert_called_once()
```

### 6. Clean Up After Tests

The `test_db` fixture automatically cleans up after each test, but if you create external resources, clean them up:

```python
async def test_with_cleanup(self, test_db):
    # Create resources
    user = await UserFactory.create_customer()
    
    # Your test logic
    ...
    
    # Cleanup (if needed beyond what test_db does)
    # Usually not necessary with test_db fixture
```

### 7. Use Parametrize for Similar Tests

```python
@pytest.mark.parametrize("role,expected", [
    (Role.CUSTOMER, "customer"),
    (Role.ADMIN, "admin"),
    (Role.SELLER, "seller"),
])
async def test_user_roles(self, test_db, role, expected):
    user = await UserFactory.create_customer()
    user.roles = [role]
    assert role in user.roles
```

---

## 🎯 Common Patterns

### Testing API Endpoints

```python
async def test_api_endpoint(self, client: AsyncClient, test_customer: User):
    # Make request
    response = await client.get("/api/users")
    
    # Check status code
    assert response.status_code == 200
    
    # Check response data
    data = response.json()
    assert "users" in data
    assert len(data["users"]) > 0
```

### Testing with Authentication

```python
async def test_authenticated_endpoint(
    self,
    client: AsyncClient,
    test_customer: User,
    customer_token: str
):
    response = await client.get(
        "/api/profile",
        cookies={"access_token": customer_token}
    )
    assert response.status_code == 200
```

### Testing Authorization

```python
async def test_unauthorized_access(
    self,
    client: AsyncClient,
    test_customer: User,
    customer_token: str
):
    # Create another user
    other_user = await UserFactory.create_customer()
    
    # Try to access other user's data
    response = await client.put(
        f"/api/users/{other_user.id}",
        cookies={"access_token": customer_token},
        json={"name": "Hacked"}
    )
    
    # Should be unauthorized
    assert response.status_code == 401
```

### Testing Database Operations

```python
async def test_database_create(self, test_db):
    # Create a document
    user = await UserFactory.create_customer(name="Test User")
    
    # Verify it exists in database
    db_user = await User.get(user.id)
    assert db_user is not None
    assert db_user.name == "Test User"

async def test_database_update(self, test_db):
    user = await UserFactory.create_customer()
    
    # Update
    user.name = "Updated Name"
    await user.save()
    
    # Verify update
    updated_user = await User.get(user.id)
    assert updated_user.name == "Updated Name"
```

### Testing Error Cases

```python
async def test_404_not_found(self, client: AsyncClient):
    response = await client.get("/api/users/invalid_id_123")
    assert response.status_code == 404

async def test_400_bad_request(self, client: AsyncClient):
    response = await client.post("/api/users", json={})
    assert response.status_code == 400
```

---

## 🐛 Troubleshooting

### Common Issues and Solutions

#### Issue: Tests fail with "Database connection error"

**Solution:** Make sure MongoDB is running and accessible.

```bash
# Check if MongoDB is running
mongosh

# Or start Docker MongoDB if using Docker
docker-compose up -d mongodb
```

#### Issue: "Fixture 'test_db' not found"

**Solution:** Make sure you're importing from conftest properly and the fixture is defined.

#### Issue: Tests are slow

**Solutions:**
1. Use `@pytest.mark.slow` for slow tests and exclude them during development
2. Use factories for quick test data creation
3. Mock external services
4. Use database cleanup only when necessary

```bash
# Run only fast tests
pytest -m "not slow"
```

#### Issue: "RuntimeError: Event loop is closed"

**Solution:** Ensure you're using `@pytest.mark.asyncio` decorator for async tests.

#### Issue: Import errors

**Solution:** Make sure the server directory is in your Python path:

```python
# Add to top of test file if needed
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
```

---

## 📈 Checking Code Coverage

After running tests with coverage, you can see which parts of your code are tested:

```bash
# Generate coverage report
pytest --cov=core --cov-report=html

# Open the HTML report
open htmlcov/index.html  # macOS
xdg-open htmlcov/index.html  # Linux
start htmlcov/index.html  # Windows
```

Aim for at least 80% code coverage for critical features.

---

## 🎓 Learning Resources

- [Pytest Documentation](https://docs.pytest.org/)
- [Pytest-Asyncio Documentation](https://pytest-asyncio.readthedocs.io/)
- [FastAPI Testing Guide](https://fastapi.tiangolo.com/tutorial/testing/)
- [Beanie Documentation](https://beanie-odm.dev/)

---

## 💡 Tips for Success

1. **Write tests as you code**: Don't wait until the end
2. **Test edge cases**: Not just happy paths
3. **Keep tests independent**: Each test should run in isolation
4. **Use meaningful assertions**: Make it clear what you're testing
5. **Review test failures carefully**: They often reveal bugs
6. **Maintain your test code**: Keep it clean like production code
7. **Run tests before committing**: Catch issues early

---

## 📝 Next Steps

1. **Explore existing tests**: Look at examples in the `tests/` directory
2. **Write your first test**: Start with a simple endpoint test
3. **Add factories for your models**: Make test data creation easy
4. **Increase coverage**: Gradually add tests for uncovered code
5. **Integrate with CI/CD**: Run tests automatically on every commit

---

## 🤝 Contributing

When adding new features:

1. Write tests for the new functionality
2. Ensure all tests pass: `pytest`
3. Check coverage: `pytest --cov=core`
4. Update this guide if you add new testing patterns

---

## 📞 Need Help?

- Check the example tests in `tests/` directory
- Review the fixtures in `conftest.py`
- Look at the factories in `factories.py`
- Ask your team for guidance

Happy Testing! 🎉
