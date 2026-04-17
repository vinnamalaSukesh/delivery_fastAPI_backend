"""
Test data factories for creating test objects.
These factories help you create test data easily without repeating code.
"""

from datetime import datetime, timezone, timedelta
from typing import List, Optional
from beanie import PydanticObjectId
import random
import string

from core.common.models.auth import User, Role, UserSegments, Region
from core.common.models.address import Address
from core.common.models.order import Order, OrderStatus
from core.common.models.cart import Cart


# ==================== HELPER FUNCTIONS ====================

def random_string(length: int = 10) -> str:
    """Generate a random string of given length."""
    return ''.join(random.choices(string.ascii_letters, k=length))


def random_email() -> str:
    """Generate a random email address."""
    return f"{random_string(8)}@test.com"


def random_phone() -> str:
    """Generate a random phone number."""
    return f"+1{random.randint(1000000000, 9999999999)}"


def random_price() -> float:
    """Generate a random price between 10 and 1000."""
    return round(random.uniform(10.0, 1000.0), 2)


# ==================== USER FACTORIES ====================

class UserFactory:
    """Factory for creating User instances."""
    
    @staticmethod
    async def create_customer(
        name: Optional[str] = None,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        is_active: bool = True,
        **kwargs
    ) -> User:
        """
        Create a customer user.
        
        Example:
            user = await UserFactory.create_customer(name="John Doe")
        """
        user = User(
            name=name or f"Customer {random_string(5)}",
            email=email or random_email(),
            phone=phone or random_phone(),
            hashed_password="$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyB9z5L5cY3u",  # "password123"
            roles=[Role.CUSTOMER],
            is_active=is_active,
            created_at=datetime.now(timezone.utc),
            **kwargs
        )
        await user.insert()
        return user
    
    @staticmethod
    async def create_admin(
        name: Optional[str] = None,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        **kwargs
    ) -> User:
        """
        Create an admin user.
        
        Example:
            admin = await UserFactory.create_admin(name="Admin User")
        """
        user = User(
            name=name or f"Admin {random_string(5)}",
            email=email or random_email(),
            phone=phone or random_phone(),
            hashed_password="$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyB9z5L5cY3u",
            roles=[Role.ADMIN],
            is_active=True,
            created_at=datetime.now(timezone.utc),
            **kwargs
        )
        await user.insert()
        return user
    
    @staticmethod
    async def create_seller(
        name: Optional[str] = None,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        **kwargs
    ) -> User:
        """
        Create a seller user.
        
        Example:
            seller = await UserFactory.create_seller(name="Seller User")
        """
        user = User(
            name=name or f"Seller {random_string(5)}",
            email=email or random_email(),
            phone=phone or random_phone(),
            hashed_password="$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyB9z5L5cY3u",
            roles=[Role.SELLER],
            is_active=True,
            created_at=datetime.now(timezone.utc),
            **kwargs
        )
        await user.insert()
        return user
    
    @staticmethod
    async def create_delivery_person(
        name: Optional[str] = None,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        **kwargs
    ) -> User:
        """
        Create a delivery person user.
        
        Example:
            delivery_person = await UserFactory.create_delivery_person()
        """
        user = User(
            name=name or f"Delivery {random_string(5)}",
            email=email or random_email(),
            phone=phone or random_phone(),
            hashed_password="$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyB9z5L5cY3u",
            roles=[Role.DELIVERY_PERSON],
            is_active=True,
            created_at=datetime.now(timezone.utc),
            **kwargs
        )
        await user.insert()
        return user
    
    @staticmethod
    async def create_batch(count: int = 5, role: Role = Role.CUSTOMER) -> List[User]:
        """
        Create multiple users at once.
        
        Example:
            users = await UserFactory.create_batch(10, Role.CUSTOMER)
        """
        users = []
        for i in range(count):
            if role == Role.CUSTOMER:
                user = await UserFactory.create_customer()
            elif role == Role.ADMIN:
                user = await UserFactory.create_admin()
            elif role == Role.SELLER:
                user = await UserFactory.create_seller()
            else:
                user = await UserFactory.create_delivery_person()
            users.append(user)
        return users


# ==================== REGION FACTORY ====================

class RegionFactory:
    """Factory for creating Region instances."""
    
    @staticmethod
    async def create_region(
        name: Optional[str] = None,
        code: Optional[str] = None,
        h3_indices: Optional[List[str]] = None,
        is_active: bool = True,
        **kwargs
    ) -> Region:
        """
        Create a region.
        
        Example:
            region = await RegionFactory.create_region(name="New York")
        """
        region = Region(
            name=name or f"Region {random_string(5)}",
            code=code or f"RG{random.randint(1000, 9999)}",
            h3_indices=h3_indices or ["891f1d4a9ffffff"],
            resolution=9,
            is_active=is_active,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            **kwargs
        )
        await region.insert()
        return region
    
    @staticmethod
    async def create_batch(count: int = 3) -> List[Region]:
        """
        Create multiple regions.
        
        Example:
            regions = await RegionFactory.create_batch(5)
        """
        regions = []
        for i in range(count):
            region = await RegionFactory.create_region()
            regions.append(region)
        return regions


# ==================== ADDRESS FACTORY ====================

class AddressFactory:
    """Factory for creating Address instances."""
    
    @staticmethod
    async def create_address(
        user_id: PydanticObjectId,
        label: Optional[str] = None,
        street: Optional[str] = None,
        city: Optional[str] = None,
        **kwargs
    ) -> Address:
        """
        Create an address for a user.
        
        Example:
            address = await AddressFactory.create_address(user.id, label="Home")
        """
        address = Address(
            user_id=user_id,
            label=label or "Home",
            street=street or f"{random.randint(1, 999)} Main St",
            city=city or "Test City",
            state="Test State",
            zip_code=f"{random.randint(10000, 99999)}",
            country="Test Country",
            latitude=random.uniform(20.0, 50.0),
            longitude=random.uniform(-120.0, -70.0),
            is_default=False,
            created_at=datetime.now(timezone.utc),
            **kwargs
        )
        await address.insert()
        return address


# ==================== CART FACTORY ====================

class CartFactory:
    """Factory for creating Cart instances."""
    
    @staticmethod
    async def create_cart(
        user_id: PydanticObjectId,
        items: Optional[List] = None,
        **kwargs
    ) -> Cart:
        """
        Create a cart for a user.
        
        Example:
            cart = await CartFactory.create_cart(user.id)
        """
        cart = Cart(
            user_id=user_id,
            items=items or [],
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            **kwargs
        )
        await cart.insert()
        return cart


# ==================== ORDER FACTORY ====================

class OrderFactory:
    """Factory for creating Order instances."""
    
    @staticmethod
    async def create_order(
        user_id: PydanticObjectId,
        total_amount: Optional[float] = None,
        status: OrderStatus = OrderStatus.PENDING,
        **kwargs
    ) -> Order:
        """
        Create an order for a user.
        
        Example:
            order = await OrderFactory.create_order(user.id, total_amount=100.50)
        """
        order = Order(
            user_id=user_id,
            total_amount=total_amount or random_price(),
            status=status,
            items=[],
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            **kwargs
        )
        await order.insert()
        return order
    
    @staticmethod
    async def create_batch_for_user(
        user_id: PydanticObjectId,
        count: int = 3
    ) -> List[Order]:
        """
        Create multiple orders for a user.
        
        Example:
            orders = await OrderFactory.create_batch_for_user(user.id, 5)
        """
        orders = []
        for i in range(count):
            order = await OrderFactory.create_order(user_id)
            orders.append(order)
        return orders
