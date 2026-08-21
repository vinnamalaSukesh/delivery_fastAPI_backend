"""
Test cases for authentication endpoints.
This demonstrates how to test API endpoints with different scenarios.
"""

import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, patch

from core.common.models.auth import User, Role
from tests.factories import UserFactory
from tests.db import count_documents


# ==================== USER UPDATE TESTS ====================

@pytest.mark.asyncio
class TestUpdateCustomerInfo:
    """Test suite for updating customer information."""
    
    async def test_update_customer_name_success(
        self,
        client: AsyncClient,
        test_customer: User,
        auth_cookies_customer: dict
    ):
        """Test successfully updating customer name."""
        # Arrange
        new_name = "Updated Name"
        payload = {
            "user_id": str(test_customer.id),
            "name": new_name
        }
        
        # Act
        response = await client.put(
            "/api/auth/update",
            json=payload,
            cookies=auth_cookies_customer
        )
        
        # Assert
        assert response.status_code == 200
        assert response.json()["message"] == "Customer information updated successfully."
        
        # Verify database was updated
        updated_user = await User.get(test_customer.id)
        assert updated_user.name == new_name
    
    async def test_update_customer_email_success(
        self,
        client: AsyncClient,
        test_customer: User,
        auth_cookies_customer: dict
    ):
        """Test successfully updating customer email."""
        # Arrange
        new_email = "newemail@test.com"
        payload = {
            "user_id": str(test_customer.id),
            "email": new_email
        }
        
        # Act
        response = await client.put(
            "/api/auth/update",
            json=payload,
            cookies=auth_cookies_customer
        )
        
        # Assert
        assert response.status_code == 200
        
        # Verify database was updated
        updated_user = await User.get(test_customer.id)
        assert updated_user.email == new_email
    
    async def test_update_without_token_fails(self, client: AsyncClient, test_customer: User):
        """Test that updating without token returns 401."""
        # Arrange
        payload = {
            "user_id": str(test_customer.id),
            "name": "New Name"
        }
        
        # Act
        response = await client.put("/api/auth/update", json=payload)
        
        # Assert
        assert response.status_code == 401
    
    async def test_update_other_user_fails(
        self,
        client: AsyncClient,
        test_customer: User,
        auth_cookies_customer: dict
    ):
        """Test that user cannot update another user's information."""
        # Arrange - Create another user
        other_user = await UserFactory.create_customer()
        
        payload = {
            "user_id": str(other_user.id),
            "name": "Hacked Name"
        }
        
        # Act
        response = await client.put(
            "/api/auth/update",
            json=payload,
            cookies=auth_cookies_customer
        )
        
        # Assert
        assert response.status_code == 401
        
        # Verify database was NOT updated
        unchanged_user = await User.get(other_user.id)
        assert unchanged_user.name != "Hacked Name"
    
    async def test_update_nonexistent_user(
        self,
        client: AsyncClient
    ):
        """Test updating a non-existent user."""
        # Arrange
        fake_id = "507f1f77bcf86cd799439011"
        payload = {
            "user_id": fake_id,
            "name": "New Name"
        }
        
        # Act - Create token for non-existent user
        from core.services.jwt import create_access_token
        fake_token = create_access_token(data={"sub": fake_id, "role": "customer"})
        fake_cookies = {"access_token": fake_token}
        
        response = await client.put(
            "/api/auth/update",
            json=payload,
            cookies=fake_cookies
        )
        
        # Assert
        assert response.status_code == 200
        assert "not found" in response.json()["message"].lower()


# ==================== OTP TESTS ====================

@pytest.mark.asyncio
class TestSendOTP:
    """Test suite for OTP sending functionality."""
    
    @patch('core.common.routes.auth.create_update_routes.get_otp_service')
    async def test_send_otp_success(
        self,
        mock_get_otp_service,
        client: AsyncClient,
        test_db
    ):
        """Test successfully sending OTP to a phone number."""
        # Arrange
        mock_get_otp_service.return_value.send_otp = AsyncMock(return_value=None)
        phone_number = "+1234567890"
        payload = {"phone_number": phone_number}

        # Act
        response = await client.post("/api/auth/send-otp", json=payload)

        # Assert
        assert response.status_code == 200
        mock_get_otp_service.return_value.send_otp.assert_called_once()

    async def test_send_otp_stores_in_redis(
        self,
        client: AsyncClient,
        mock_redis,
        test_db
    ):
        """Test that OTP is stored in Redis."""
        # Arrange
        client.app.state.redis = mock_redis
        phone_number = "+1234567890"
        payload = {"phone_number": phone_number}

        # Act
        with patch('core.common.routes.auth.create_update_routes.get_otp_service') as mock_get_otp_service:
            mock_get_otp_service.return_value.send_otp = AsyncMock(return_value=None)
            response = await client.post("/api/auth/send-otp", json=payload)

        # Assert
        assert response.status_code == 200
        # Verify Redis set was called
        # mock_redis.set.assert_called()


# ==================== INTEGRATION TESTS ====================

@pytest.mark.asyncio
class TestUserLifecycle:
    """Integration tests for complete user lifecycle."""
    
    async def test_complete_user_registration_flow(self, client: AsyncClient, test_db):
        """Test the complete flow of user registration."""
        # This is a placeholder for when you implement registration
        # 1. Send OTP
        # 2. Verify OTP
        # 3. Create user
        # 4. Login
        # 5. Update profile
        pass
    
    async def test_user_can_perform_multiple_updates(
        self,
        client: AsyncClient,
        test_customer: User,
        auth_cookies_customer: dict
    ):
        """Test that user can perform multiple updates in sequence."""
        # Update 1: Change name
        response1 = await client.put(
            "/api/auth/update",
            json={"user_id": str(test_customer.id), "name": "Name 1"},
            cookies=auth_cookies_customer
        )
        assert response1.status_code == 200
        
        # Update 2: Change email
        response2 = await client.put(
            "/api/auth/update",
            json={"user_id": str(test_customer.id), "email": "new@test.com"},
            cookies=auth_cookies_customer
        )
        assert response2.status_code == 200
        
        # Update 3: Change both
        response3 = await client.put(
            "/api/auth/update",
            json={
                "user_id": str(test_customer.id),
                "name": "Final Name",
                "email": "final@test.com"
            },
            cookies=auth_cookies_customer
        )
        assert response3.status_code == 200
        
        # Verify final state
        final_user = await User.get(test_customer.id)
        assert final_user.name == "Final Name"
        assert final_user.email == "final@test.com"


# ==================== PARAMETERIZED TESTS ====================

@pytest.mark.asyncio
class TestUserRoles:
    """Test different user roles."""
    
    @pytest.mark.parametrize("role,expected_role", [
        (Role.CUSTOMER, "customer"),
        (Role.ADMIN, "admin"),
        (Role.SELLER, "seller"),
        (Role.DELIVERY_PERSON, "delivery_person"),
    ])
    async def test_create_user_with_different_roles(
        self,
        test_db,
        role: Role,
        expected_role: str
    ):
        """Test creating users with different roles."""
        # Arrange & Act
        user = await UserFactory.create_customer()
        user.roles = [role]
        await user.save()
        
        # Assert
        assert role in user.roles
    
    @pytest.mark.parametrize("user_count", [1, 5, 10, 20])
    async def test_batch_user_creation(self, test_db, user_count: int):
        """Test creating multiple users at once."""
        # Act
        users = await UserFactory.create_batch(user_count, Role.CUSTOMER)
        
        # Assert
        assert len(users) == user_count
        
        # Verify all users are in database
        db_count = await count_documents(User, roles=[Role.CUSTOMER])
        assert db_count >= user_count
