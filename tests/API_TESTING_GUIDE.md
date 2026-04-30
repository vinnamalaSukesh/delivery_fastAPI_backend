# 🚀 API Route Testing Guide

## Why Test API Routes?

Yes, you **should absolutely test your API routes**! Here's why:

### ✅ Benefits of API Testing

1. **Catch bugs early** - Find issues before they reach production
2. **Prevent regressions** - Ensure fixes don't break working code
3. **Document behavior** - Tests show how your API should work
4. **Refactor safely** - Change code confidently knowing tests will catch breaks
5. **Validate business logic** - Ensure your endpoints do what they should
6. **Test edge cases** - Cover scenarios users might encounter

---

## 🎯 What to Test in API Routes

### 1. Happy Path (Success Cases)
- Valid requests return correct status codes (200, 201, etc.)
- Response data matches expected format
- Database operations succeed
- Related data is created/updated correctly

### 2. Authentication & Authorization
- Unauthenticated requests are rejected (401)
- Users can only access their own data
- Role-based permissions work correctly
- Cookie authentication works

### 3. Validation & Error Handling
- Invalid data returns 400 Bad Request
- Missing required fields are caught
- Non-existent resources return 404
- Duplicate entries return appropriate errors

### 4. Business Logic
- Calculations are correct (totals, discounts, etc.)
- Status transitions work (pending → approved, etc.)
- Constraints are enforced (limits, quotas, etc.)
- Side effects happen (emails sent, notifications, etc.)

### 5. Edge Cases
- Empty lists/arrays
- Null/None values
- Large datasets
- Boundary values (min/max)

---

## 📁 How to Organize API Tests

Organize tests by feature/module:

```
tests/
├── auth/
│   ├── test_auth_routes.py        # Login, register, OTP
│   └── test_user_routes.py        # User profile, update
├── orders/
│   ├── test_order_creation.py     # Creating orders
│   ├── test_order_management.py   # Update, cancel, status
│   └── test_order_retrieval.py    # Get, list, filter
├── cart/
│   ├── test_cart_operations.py    # Add, remove, update
│   └── test_cart_checkout.py      # Checkout flow
├── restaurant/
│   ├── test_restaurant_crud.py    # Create, read, update, delete
│   └── test_menu_routes.py        # Menu management
└── coupons/
    ├── test_coupon_validation.py  # Validate coupons
    └── test_coupon_application.py # Apply to orders
```

---

## 📝 API Testing Patterns

### Pattern 1: Basic GET Request

```python
@pytest.mark.asyncio
async def test_get_user_profile(
    client: AsyncClient,
    test_customer: User,
    auth_cookies_customer: dict
):
    """Test getting user profile."""
    # Act
    response = await client.get(
        f"/api/users/{test_customer.id}",
        cookies=auth_cookies_customer
    )
    
    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == test_customer.name
    assert data["email"] == test_customer.email
```

### Pattern 2: POST Request (Create)

```python
@pytest.mark.asyncio
async def test_create_address(
    client: AsyncClient,
    test_customer: User,
    auth_cookies_customer: dict
):
    """Test creating a new address."""
    # Arrange
    address_data = {
        "label": "Home",
        "street": "123 Main St",
        "city": "New York",
        "state": "NY",
        "zip_code": "10001"
    }
    
    # Act
    response = await client.post(
        "/api/addresses",
        json=address_data,
        cookies=auth_cookies_customer
    )
    
    # Assert
    assert response.status_code == 201
    data = response.json()
    assert data["label"] == "Home"
    assert data["street"] == "123 Main St"
    
    # Verify in database
    from core.common.models.address import Address
    addresses = await Address.find(Address.user_id == test_customer.id).to_list()
    assert len(addresses) == 1
```

### Pattern 3: PUT Request (Update)

```python
@pytest.mark.asyncio
async def test_update_order_status(
    client: AsyncClient,
    test_customer: User,
    auth_cookies_customer: dict
):
    """Test updating order status."""
    # Arrange
    from tests.factories import OrderFactory
    from core.common.models.order import OrderStatus
    
    order = await OrderFactory.create_order(
        test_customer.id,
        status=OrderStatus.PENDING
    )
    
    # Act
    response = await client.put(
        f"/api/orders/{order.id}/status",
        json={"status": "CONFIRMED"},
        cookies=auth_cookies_customer
    )
    
    # Assert
    assert response.status_code == 200
    
    # Verify in database
    from core.common.models.order import Order
    updated_order = await Order.get(order.id)
    assert updated_order.status == OrderStatus.CONFIRMED
```

### Pattern 4: DELETE Request

```python
@pytest.mark.asyncio
async def test_delete_address(
    client: AsyncClient,
    test_customer: User,
    auth_cookies_customer: dict
):
    """Test deleting an address."""
    # Arrange
    from tests.factories import AddressFactory
    address = await AddressFactory.create_address(test_customer.id)
    
    # Act
    response = await client.delete(
        f"/api/addresses/{address.id}",
        cookies=auth_cookies_customer
    )
    
    # Assert
    assert response.status_code == 204  # No Content
    
    # Verify deleted from database
    from core.common.models.address import Address
    deleted_address = await Address.get(address.id)
    assert deleted_address is None
```

### Pattern 5: Testing Authorization

```python
@pytest.mark.asyncio
async def test_user_cannot_update_other_users_order(
    client: AsyncClient,
    test_customer: User,
    auth_cookies_customer: dict
):
    """Test that users cannot modify other users' orders."""
    # Arrange - Create another user and their order
    from tests.factories import UserFactory, OrderFactory
    other_user = await UserFactory.create_customer()
    other_order = await OrderFactory.create_order(other_user.id)
    
    # Act - Try to update other user's order
    response = await client.put(
        f"/api/orders/{other_order.id}",
        json={"status": "CANCELLED"},
        cookies=auth_cookies_customer
    )
    
    # Assert - Should be unauthorized
    assert response.status_code == 401  # or 403 Forbidden
```

### Pattern 6: Testing Validation

```python
@pytest.mark.asyncio
async def test_create_order_with_invalid_data(
    client: AsyncClient,
    test_customer: User,
    auth_cookies_customer: dict
):
    """Test creating order with invalid data fails."""
    # Arrange - Invalid data (missing required fields)
    invalid_data = {
        "items": []  # Empty items
    }
    
    # Act
    response = await client.post(
        "/api/orders",
        json=invalid_data,
        cookies=auth_cookies_customer
    )
    
    # Assert
    assert response.status_code == 400  # Bad Request
    assert "error" in response.json()
```

### Pattern 7: Testing Pagination

```python
@pytest.mark.asyncio
async def test_get_orders_with_pagination(
    client: AsyncClient,
    test_customer: User,
    auth_cookies_customer: dict
):
    """Test getting paginated list of orders."""
    # Arrange - Create 15 orders
    from tests.factories import OrderFactory
    for i in range(15):
        await OrderFactory.create_order(test_customer.id)
    
    # Act - Get first page
    response = await client.get(
        "/api/orders?page=1&limit=10",
        cookies=auth_cookies_customer
    )
    
    # Assert
    assert response.status_code == 200
    data = response.json()
    assert len(data["orders"]) == 10
    assert data["total"] == 15
    assert data["page"] == 1
```

### Pattern 8: Testing Search/Filtering

```python
@pytest.mark.asyncio
async def test_search_restaurants_by_name(client: AsyncClient):
    """Test searching restaurants by name."""
    # Arrange - Create restaurants
    from tests.factories import RestaurantFactory  # You'll need to create this
    await RestaurantFactory.create(name="Pizza Palace")
    await RestaurantFactory.create(name="Burger King")
    await RestaurantFactory.create(name="Pizza Hut")
    
    # Act - Search for "pizza"
    response = await client.get("/api/restaurants?search=pizza")
    
    # Assert
    assert response.status_code == 200
    data = response.json()
    assert len(data["restaurants"]) == 2
    names = [r["name"] for r in data["restaurants"]]
    assert "Pizza Palace" in names
    assert "Pizza Hut" in names
```

### Pattern 9: Testing with Mock External Services

```python
@pytest.mark.asyncio
async def test_send_otp_mocks_sms(
    client: AsyncClient,
    test_db,
    mock_redis
):
    """Test OTP sending with mocked SMS service."""
    from unittest.mock import patch, AsyncMock
    
    # Arrange
    client.app.state.redis = mock_redis
    phone = "+1234567890"
    
    # Act
    with patch('core.services.otp.send_sms', return_value=True) as mock_sms:
        response = await client.post(
            "/api/auth/send-otp",
            json={"phone_number": phone}
        )
    
    # Assert
    assert response.status_code == 200
    # Verify SMS was "sent" (mocked)
    mock_sms.assert_called_once()
```

### Pattern 10: Testing Complex Workflows

```python
@pytest.mark.asyncio
async def test_complete_order_checkout_flow(
    client: AsyncClient,
    test_customer: User,
    auth_cookies_customer: dict
):
    """Test complete checkout flow from cart to order."""
    # Step 1: Add items to cart
    response1 = await client.post(
        "/api/cart/items",
        json={"item_id": "item123", "quantity": 2},
        cookies=auth_cookies_customer
    )
    assert response1.status_code == 200
    
    # Step 2: Apply coupon
    response2 = await client.post(
        "/api/cart/apply-coupon",
        json={"coupon_code": "SAVE10"},
        cookies=auth_cookies_customer
    )
    assert response2.status_code == 200
    
    # Step 3: Checkout
    response3 = await client.post(
        "/api/cart/checkout",
        json={"address_id": "addr123", "payment_method": "card"},
        cookies=auth_cookies_customer
    )
    assert response3.status_code == 201
    order_id = response3.json()["order_id"]
    
    # Step 4: Verify order created
    from core.common.models.order import Order
    order = await Order.get(order_id)
    assert order is not None
    assert order.user_id == test_customer.id
    
    # Step 5: Verify cart is empty
    response4 = await client.get(
        "/api/cart",
        cookies=auth_cookies_customer
    )
    assert len(response4.json()["items"]) == 0
```

---

## 🎯 What Routes Should You Test?

Based on your project structure, here are the routes to test:

### ✅ Priority 1: Critical Business Logic
1. **Authentication** (`/api/auth/*`)
   - Send OTP
   - Verify OTP
   - Login
   - Update profile

2. **Orders** (`/api/orders/*`)
   - Create order
   - Get orders
   - Update order status
   - Cancel order

3. **Cart** (`/api/cart/*`)
   - Add items
   - Update quantities
   - Remove items
   - Checkout

### ✅ Priority 2: Core Features
4. **Restaurants** (`/api/restaurants/*`)
   - List restaurants
   - Get restaurant details
   - Create/Update (admin)

5. **Menu** (`/api/menu/*`)
   - Get menu items
   - Create/Update items (restaurant owner)

6. **Coupons** (`/api/coupons/*`)
   - Validate coupon
   - Apply coupon
   - List available coupons

### ✅ Priority 3: Supporting Features
7. **Addresses** (`/api/addresses/*`)
8. **Reviews** (`/api/reviews/*`)
9. **Search** (`/api/search/*`)
10. **Admin** (`/api/admin/*`)

---

## 🏃 Quick Start Example

Create `tests/orders/test_order_routes.py`:

```python
import pytest
from httpx import AsyncClient
from core.common.models.auth import User
from core.common.models.order import Order, OrderStatus
from tests.factories import UserFactory, OrderFactory


@pytest.mark.asyncio
class TestOrderRoutes:
    """Test order-related API endpoints."""
    
    async def test_get_user_orders(
        self,
        client: AsyncClient,
        test_customer: User,
        auth_cookies_customer: dict,
        test_db
    ):
        """Test getting user's orders."""
        # Arrange - Create some orders
        order1 = await OrderFactory.create_order(test_customer.id, total_amount=50.0)
        order2 = await OrderFactory.create_order(test_customer.id, total_amount=75.0)
        
        # Act
        response = await client.get(
            "/api/orders",
            cookies=auth_cookies_customer
        )
        
        # Assert
        assert response.status_code == 200
        data = response.json()
        assert len(data["orders"]) >= 2
    
    async def test_create_order(
        self,
        client: AsyncClient,
        test_customer: User,
        auth_cookies_customer: dict,
        test_db
    ):
        """Test creating a new order."""
        # Arrange
        order_data = {
            "items": [
                {"item_id": "item123", "quantity": 2, "price": 10.0}
            ],
            "total_amount": 20.0,
            "address_id": "addr123"
        }
        
        # Act
        response = await client.post(
            "/api/orders",
            json=order_data,
            cookies=auth_cookies_customer
        )
        
        # Assert
        assert response.status_code == 201
        data = response.json()
        assert "order_id" in data
        
        # Verify in database
        order = await Order.get(data["order_id"])
        assert order is not None
        assert order.user_id == test_customer.id
```

---

## 💡 Best Practices

1. **Test one thing at a time** - Each test should verify one behavior
2. **Use descriptive names** - `test_user_cannot_delete_others_order` not `test_delete`
3. **Follow AAA pattern** - Arrange, Act, Assert
4. **Mock external services** - Don't send real SMS/emails in tests
5. **Clean up after tests** - Use `test_db` fixture for automatic cleanup
6. **Test error cases** - Not just happy paths
7. **Use factories** - Create test data easily
8. **Verify database changes** - Don't just check HTTP response

---

## 🚀 Next Steps

1. **Start with one module** - Pick auth or orders
2. **Write basic tests** - GET, POST, PUT, DELETE
3. **Add error cases** - Invalid data, unauthorized access
4. **Test business logic** - Calculations, validations
5. **Expand coverage** - Add more modules
6. **Run regularly** - Before every commit

---

## 📊 Measuring Success

```bash
# Check how many routes are tested
uv run pytest --cov=core.common.routes --cov-report=term-missing

# See coverage by module
uv run pytest --cov=core.common.routes.auth
uv run pytest --cov=core.common.routes.orders
```

Aim for:
- **Critical routes**: 90%+ coverage
- **Core features**: 80%+ coverage
- **Supporting features**: 60%+ coverage

---

**Ready to test your API routes?** Start with the Quick Start Example above! 🎉
