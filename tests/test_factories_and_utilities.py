"""
Test cases demonstrating various testing patterns.
This shows how to use factories, database utilities, and different testing techniques.
"""

import pytest
from datetime import datetime, timezone

from core.common.models.auth import User, Role, Region
from core.common.models.address import Address
from tests.factories import UserFactory, RegionFactory, AddressFactory
from tests.db import (
    create_document,
    create_multiple_documents,
    clear_collection,
    count_documents,
    get_or_create,
    update_document,
    now_utc
)


# ==================== FACTORY USAGE EXAMPLES ====================

@pytest.mark.asyncio
class TestUserFactory:
    """Demonstrate how to use factories to create test data."""
    
    async def test_create_single_customer(self, test_db):
        """Test creating a single customer using factory."""
        # Act
        user = await UserFactory.create_customer(
            name="John Doe",
            email="john@example.com"
        )
        
        # Assert
        assert user.name == "John Doe"
        assert user.email == "john@example.com"
        assert Role.CUSTOMER in user.roles
        assert user.is_active is True
    
    async def test_create_multiple_users_with_batch(self, test_db):
        """Test creating multiple users at once."""
        # Act
        users = await UserFactory.create_batch(count=5, role=Role.CUSTOMER)
        
        # Assert
        assert len(users) == 5
        for user in users:
            assert Role.CUSTOMER in user.roles
            assert user.id is not None
    
    async def test_create_different_user_types(self, test_db):
        """Test creating different types of users."""
        # Act
        customer = await UserFactory.create_customer()
        admin = await UserFactory.create_admin()
        seller = await UserFactory.create_seller()
        delivery = await UserFactory.create_delivery_person()
        
        # Assert
        assert Role.CUSTOMER in customer.roles
        assert Role.ADMIN in admin.roles
        assert Role.SELLER in seller.roles
        assert Role.DELIVERY_PERSON in delivery.roles
    
    async def test_create_user_with_custom_attributes(self, test_db):
        """Test creating user with additional custom attributes."""
        # Act
        user = await UserFactory.create_customer(
            name="Jane Doe",
            email="jane@example.com",
            is_active=False
        )
        
        # Assert
        assert user.name == "Jane Doe"
        assert user.is_active is False


@pytest.mark.asyncio
class TestRegionFactory:
    """Demonstrate region factory usage."""
    
    async def test_create_region(self, test_db):
        """Test creating a region."""
        # Act
        region = await RegionFactory.create_region(
            name="California",
            code="CA-001"
        )
        
        # Assert
        assert region.name == "California"
        assert region.code == "CA-001"
        assert region.is_active is True
    
    async def test_create_multiple_regions(self, test_db):
        """Test creating multiple regions."""
        # Act
        regions = await RegionFactory.create_batch(count=3)
        
        # Assert
        assert len(regions) == 3
        for region in regions:
            assert region.id is not None
            assert region.is_active is True


@pytest.mark.asyncio
class TestAddressFactory:
    """Demonstrate address factory usage."""
    
    async def test_create_address_for_user(self, test_db):
        """Test creating an address for a user."""
        # Arrange
        user = await UserFactory.create_customer()
        
        # Act
        address = await AddressFactory.create_address(
            user_id=user.id,
            label="Home",
            street="123 Main St",
            city="New York"
        )
        
        # Assert
        assert address.user_id == user.id
        assert address.label == "Home"
        assert address.street == "123 Main St"
        assert address.city == "New York"


# ==================== DATABASE UTILITIES EXAMPLES ====================

@pytest.mark.asyncio
class TestDatabaseUtilities:
    """Demonstrate database utility functions."""
    
    async def test_create_document_helper(self, test_db):
        """Test using create_document helper."""
        # Act
        user = await create_document(
            User,
            name="Test User",
            email="test@example.com",
            phone="+1234567890",
            roles=[Role.CUSTOMER],
            is_active=True,
            created_at=now_utc()
        )
        
        # Assert
        assert user.id is not None
        assert user.name == "Test User"
    
    async def test_create_multiple_documents_helper(self, test_db):
        """Test creating multiple documents at once."""
        # Arrange
        user_data = [
            {
                "name": "User 1",
                "email": "user1@test.com",
                "phone": "+1111111111",
                "roles": [Role.CUSTOMER],
                "is_active": True,
                "created_at": now_utc()
            },
            {
                "name": "User 2",
                "email": "user2@test.com",
                "phone": "+2222222222",
                "roles": [Role.CUSTOMER],
                "is_active": True,
                "created_at": now_utc()
            }
        ]
        
        # Act
        users = await create_multiple_documents(User, user_data)
        
        # Assert
        assert len(users) == 2
        assert users[0].name == "User 1"
        assert users[1].name == "User 2"
    
    async def test_count_documents_with_filters(self, test_db):
        """Test counting documents with filters."""
        # Arrange
        await UserFactory.create_batch(3, Role.CUSTOMER)
        await UserFactory.create_batch(2, Role.ADMIN)
        
        # Act
        total_count = await count_documents(User)
        customer_count = await count_documents(User, roles=[Role.CUSTOMER])
        admin_count = await count_documents(User, roles=[Role.ADMIN])
        
        # Assert
        assert total_count == 5
        assert customer_count == 3
        assert admin_count == 2
    
    async def test_get_or_create_helper(self, test_db):
        """Test get_or_create helper function."""
        # Act - First call creates
        user1, created1 = await get_or_create(
            User,
            defaults={
                "name": "Test User",
                "phone": "+1234567890",
                "roles": [Role.CUSTOMER],
                "is_active": True,
                "created_at": now_utc()
            },
            email="unique@test.com"
        )
        
        # Act - Second call retrieves existing
        user2, created2 = await get_or_create(
            User,
            defaults={
                "name": "Different Name",
                "phone": "+9999999999",
                "roles": [Role.ADMIN],
                "is_active": False,
                "created_at": now_utc()
            },
            email="unique@test.com"
        )
        
        # Assert
        assert created1 is True
        assert created2 is False
        assert user1.id == user2.id
        assert user1.name == "Test User"  # Original name, not "Different Name"
    
    async def test_update_document_helper(self, test_db):
        """Test updating document with helper."""
        # Arrange
        user = await UserFactory.create_customer(name="Original Name")
        
        # Act
        updated_user = await update_document(
            user,
            name="Updated Name",
            email="updated@test.com"
        )
        
        # Assert
        assert updated_user.name == "Updated Name"
        assert updated_user.email == "updated@test.com"
        
        # Verify in database
        db_user = await User.get(user.id)
        assert db_user.name == "Updated Name"
    
    async def test_clear_collection_helper(self, test_db):
        """Test clearing all documents from a collection."""
        # Arrange
        await UserFactory.create_batch(5, Role.CUSTOMER)
        initial_count = await count_documents(User)
        assert initial_count == 5
        
        # Act
        deleted_count = await clear_collection(User)
        
        # Assert
        assert deleted_count == 5
        final_count = await count_documents(User)
        assert final_count == 0


# ==================== RELATIONSHIP TESTS ====================

@pytest.mark.asyncio
class TestUserRegionRelationship:
    """Test relationships between users and regions."""
    
    async def test_assign_admin_to_region(self, test_db):
        """Test assigning an admin user to a region."""
        # Arrange
        admin = await UserFactory.create_admin()
        region = await RegionFactory.create_region(name="Test Region")
        
        # Act
        region.admins.append(admin)
        await region.save()
        
        # Assert
        updated_region = await Region.get(region.id, fetch_links=True)
        assert len(updated_region.admins) == 1
        assert updated_region.admins[0].id == admin.id
    
    async def test_user_with_multiple_addresses(self, test_db):
        """Test a user having multiple addresses."""
        # Arrange
        user = await UserFactory.create_customer()
        
        # Act
        home_address = await AddressFactory.create_address(
            user_id=user.id,
            label="Home"
        )
        work_address = await AddressFactory.create_address(
            user_id=user.id,
            label="Work"
        )
        
        # Assert
        user_addresses = await Address.find(Address.user_id == user.id).to_list()
        assert len(user_addresses) == 2
        labels = {addr.label for addr in user_addresses}
        assert labels == {"Home", "Work"}


# ==================== EDGE CASE TESTS ====================

@pytest.mark.asyncio
class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    async def test_create_user_without_email(self, test_db):
        """Test creating a user without email (optional field)."""
        # Act
        user = await create_document(
            User,
            name="No Email User",
            phone="+1234567890",
            roles=[Role.CUSTOMER],
            is_active=True,
            created_at=now_utc()
        )
        
        # Assert
        assert user.email is None
        assert user.phone == "+1234567890"
    
    async def test_inactive_user(self, test_db):
        """Test creating an inactive user."""
        # Act
        user = await UserFactory.create_customer(is_active=False)
        
        # Assert
        assert user.is_active is False
    
    async def test_user_with_multiple_roles(self, test_db):
        """Test user having multiple roles."""
        # Act
        user = await create_document(
            User,
            name="Multi Role User",
            email="multi@test.com",
            phone="+1234567890",
            roles=[Role.SELLER, Role.DELIVERY_PERSON],
            is_active=True,
            created_at=now_utc()
        )
        
        # Assert
        assert Role.SELLER in user.roles
        assert Role.DELIVERY_PERSON in user.roles
        assert len(user.roles) == 2


# ==================== PERFORMANCE TESTS ====================

@pytest.mark.asyncio
class TestPerformance:
    """Basic performance tests."""
    
    @pytest.mark.slow
    async def test_create_many_users_performance(self, test_db):
        """Test creating many users (marked as slow test)."""
        # Act
        users = await UserFactory.create_batch(count=50, role=Role.CUSTOMER)
        
        # Assert
        assert len(users) == 50
        db_count = await count_documents(User)
        assert db_count == 50
    
    @pytest.mark.slow
    async def test_bulk_query_performance(self, test_db):
        """Test querying many records."""
        # Arrange
        await UserFactory.create_batch(count=30, role=Role.CUSTOMER)
        
        # Act
        all_users = await User.find_all().to_list()
        
        # Assert
        assert len(all_users) == 30
