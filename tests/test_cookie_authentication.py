"""
Demonstration of how cookie authentication works in tests.
This shows how httpx AsyncClient handles cookies.
"""

import pytest
from httpx import AsyncClient
from core.common.models.auth import User
from core.services.jwt import create_access_token


@pytest.mark.asyncio
class TestCookieAuthentication:
    """Demonstrate cookie authentication in tests."""
    
    async def test_cookies_are_sent_with_request(
        self,
        client: AsyncClient,
        test_customer: User,
        test_db
    ):
        """Test that cookies are properly sent with the request."""
        # Step 1: Create a JWT token (same as your actual auth)
        token = create_access_token(
            data={"sub": str(test_customer.id), "role": "customer"}
        )
        
        # Step 2: Put token in cookies dictionary
        cookies = {"access_token": token}
        
        # Step 3: Make request with cookies
        # The AsyncClient will send these as HTTP cookies
        response = await client.put(
            "/api/auth/update",
            json={
                "user_id": str(test_customer.id),
                "name": "New Name via Cookie Auth"
            },
            cookies=cookies  # ← This sends cookies in the HTTP request!
        )
        
        # Step 4: Verify it worked
        assert response.status_code == 200
        
        # Verify database was updated
        updated_user = await User.get(test_customer.id)
        assert updated_user.name == "New Name via Cookie Auth"
    
    async def test_using_fixture_cookies(
        self,
        client: AsyncClient,
        test_customer: User,
        auth_cookies_customer: dict,  # This is just {"access_token": "token_value"}
        test_db
    ):
        """Test using the pre-built cookie fixture."""
        # The fixture already contains {"access_token": token}
        # Just pass it directly to cookies parameter
        
        response = await client.put(
            "/api/auth/update",
            json={
                "user_id": str(test_customer.id),
                "name": "Updated via Fixture"
            },
            cookies=auth_cookies_customer  # ← Uses the fixture
        )
        
        assert response.status_code == 200
        
        updated_user = await User.get(test_customer.id)
        assert updated_user.name == "Updated via Fixture"
    
    async def test_request_without_cookies_fails(
        self,
        client: AsyncClient,
        test_customer: User,
        test_db
    ):
        """Test that request without cookies is rejected."""
        # No cookies parameter = no authentication
        response = await client.put(
            "/api/auth/update",
            json={
                "user_id": str(test_customer.id),
                "name": "Should Fail"
            }
            # ← No cookies parameter!
        )
        
        # Should return 401 Unauthorized
        assert response.status_code == 401
    
    async def test_request_with_invalid_token_fails(
        self,
        client: AsyncClient,
        test_customer: User,
        test_db
    ):
        """Test that invalid token in cookies is rejected."""
        # Invalid token
        invalid_cookies = {"access_token": "invalid_token_12345"}
        
        response = await client.put(
            "/api/auth/update",
            json={
                "user_id": str(test_customer.id),
                "name": "Should Fail"
            },
            cookies=invalid_cookies
        )
        
        # Should return 401 Unauthorized
        assert response.status_code == 401


@pytest.mark.asyncio
class TestMultipleCookies:
    """Advanced cookie scenarios."""
    
    async def test_multiple_cookies_can_be_sent(
        self,
        client: AsyncClient,
        test_customer: User,
        auth_cookies_customer: dict,
        test_db
    ):
        """Test sending multiple cookies at once."""
        # You can add more cookies if needed
        cookies = {
            **auth_cookies_customer,  # access_token
            "session_id": "test_session_123",
            "language": "en"
        }
        
        response = await client.put(
            "/api/auth/update",
            json={
                "user_id": str(test_customer.id),
                "name": "Multi Cookie Test"
            },
            cookies=cookies
        )
        
        assert response.status_code == 200
    
    async def test_cookies_persist_across_requests(
        self,
        client: AsyncClient,
        test_customer: User,
        auth_cookies_customer: dict,
        test_db
    ):
        """Test making multiple requests with same cookies."""
        # Request 1
        response1 = await client.put(
            "/api/auth/update",
            json={"user_id": str(test_customer.id), "name": "Name 1"},
            cookies=auth_cookies_customer
        )
        assert response1.status_code == 200
        
        # Request 2 - same cookies work again
        response2 = await client.put(
            "/api/auth/update",
            json={"user_id": str(test_customer.id), "name": "Name 2"},
            cookies=auth_cookies_customer
        )
        assert response2.status_code == 200
        
        # Request 3 - still works
        response3 = await client.put(
            "/api/auth/update",
            json={"user_id": str(test_customer.id), "email": "new@test.com"},
            cookies=auth_cookies_customer
        )
        assert response3.status_code == 200
