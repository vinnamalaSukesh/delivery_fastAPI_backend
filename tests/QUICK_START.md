# 🚀 Quick Start - Automation Testing

## Get Started in 5 Minutes!

### 1. Install Test Dependencies

```bash
# Add pytest-cov to your dependencies
uv add pytest-cov
```

### 2. Run Your First Test

```bash
# Run all tests
pytest

# Run with verbose output
pytest -v

# Run a specific test file
pytest tests/test_factories_and_utilities.py
```

### 3. Check What's Included

Your testing setup now includes:

✅ **conftest.py** - All shared fixtures (users, database, HTTP client, etc.)  
✅ **factories.py** - Easy test data creation  
✅ **db.py** - Database helper functions  
✅ **Example tests** - Real working examples to learn from  
✅ **Pytest configuration** - In pyproject.toml  

### 4. Write Your First Test

Create a new file `tests/test_my_feature.py`:

```python
import pytest
from httpx import AsyncClient
from tests.factories import UserFactory

@pytest.mark.asyncio
class TestMyFeature:
    
    async def test_example(self, client: AsyncClient, test_db):
        """My first test!"""
        # Create test data
        user = await UserFactory.create_customer(name="John")
        
        # Make API request
        response = await client.get(f"/api/users/{user.id}")
        
        # Verify result
        assert response.status_code == 200
```

### 5. Run with Coverage

```bash
# See how much code is tested
pytest --cov=core --cov-report=term-missing
```

## 📚 What to Read Next

- **Full Guide**: Read [TESTING_GUIDE.md](TESTING_GUIDE.md) for comprehensive documentation
- **Example Tests**: Look at `tests/auth/test_auth_endpoints.py` for real examples
- **Fixtures**: Check `tests/conftest.py` to see available fixtures
- **Factories**: Review `tests/factories.py` to see how to create test data

## 🎯 Quick Tips

1. **Each test should be independent** - Don't rely on other tests
2. **Use factories** - Don't create data manually
3. **Mock external services** - SMS, email, payments, etc.
4. **Test edge cases** - Not just happy paths
5. **Run tests before committing** - Catch bugs early

## 🔥 Common Commands

```bash
# Run all tests
pytest

# Run fast tests only
pytest -m "not slow"

# Run specific test
pytest tests/auth/test_auth_endpoints.py::TestUpdateCustomerInfo::test_update_customer_name_success

# Stop at first failure
pytest -x

# Show print statements
pytest -s

# Generate HTML coverage report
pytest --cov=core --cov-report=html
open htmlcov/index.html
```

## ✅ Verify Your Setup

Run this to make sure everything works:

```bash
pytest tests/test_factories_and_utilities.py -v
```

You should see green checkmarks ✓ for passing tests!

---

**Ready to write more tests?** Check out the [Full Testing Guide](TESTING_GUIDE.md)! 🎉
