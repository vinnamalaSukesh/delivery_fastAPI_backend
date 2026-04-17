"""
Database utilities for testing.
Helper functions to work with test database.
"""

from typing import List, Type, TypeVar
from beanie import Document
from datetime import datetime, timezone

T = TypeVar('T', bound=Document)


async def create_document(model_class: Type[T], **kwargs) -> T:
    """
    Create and insert a document in the test database.
    
    Args:
        model_class: The Beanie Document class
        **kwargs: Fields to set on the document
    
    Returns:
        The created document instance
    
    Example:
        user = await create_document(User, name="John", email="john@test.com")
    """
    document = model_class(**kwargs)
    await document.insert()
    return document


async def create_multiple_documents(model_class: Type[T], data_list: List[dict]) -> List[T]:
    """
    Create multiple documents at once.
    
    Args:
        model_class: The Beanie Document class
        data_list: List of dictionaries with document fields
    
    Returns:
        List of created document instances
    
    Example:
        users = await create_multiple_documents(User, [
            {"name": "John", "email": "john@test.com"},
            {"name": "Jane", "email": "jane@test.com"}
        ])
    """
    documents = [model_class(**data) for data in data_list]
    await model_class.insert_many(documents)
    return documents


async def clear_collection(model_class: Type[T]) -> int:
    """
    Clear all documents from a collection.
    
    Args:
        model_class: The Beanie Document class
    
    Returns:
        Number of deleted documents
    
    Example:
        deleted_count = await clear_collection(User)
    """
    result = await model_class.delete_all()
    return result.deleted_count


async def count_documents(model_class: Type[T], **filters) -> int:
    """
    Count documents in a collection with optional filters.
    
    Args:
        model_class: The Beanie Document class
        **filters: Query filters
    
    Returns:
        Number of matching documents
    
    Example:
        active_users = await count_documents(User, is_active=True)
    """
    if filters:
        return await model_class.find(filters).count()
    return await model_class.find_all().count()


async def get_or_create(model_class: Type[T], defaults: dict = None, **kwargs) -> tuple[T, bool]:
    """
    Get an existing document or create a new one if it doesn't exist.
    
    Args:
        model_class: The Beanie Document class
        defaults: Default values to use when creating
        **kwargs: Query filters to find existing document
    
    Returns:
        Tuple of (document, created) where created is True if newly created
    
    Example:
        user, created = await get_or_create(
            User, 
            defaults={"name": "John"}, 
            email="john@test.com"
        )
    """
    document = await model_class.find_one(kwargs)
    
    if document:
        return document, False
    
    # Create new document
    data = {**kwargs, **(defaults or {})}
    document = model_class(**data)
    await document.insert()
    return document, True


async def update_document(document: T, **kwargs) -> T:
    """
    Update a document with new values.
    
    Args:
        document: The document instance to update
        **kwargs: Fields to update
    
    Returns:
        The updated document
    
    Example:
        updated_user = await update_document(user, name="New Name", is_active=True)
    """
    for key, value in kwargs.items():
        setattr(document, key, value)
    await document.save()
    return document


async def refresh_document(document: T) -> T:
    """
    Refresh a document from the database to get latest values.
    
    Args:
        document: The document instance to refresh
    
    Returns:
        The refreshed document
    
    Example:
        user = await refresh_document(user)
    """
    await document.sync()
    return document


def now_utc() -> datetime:
    """
    Get current UTC datetime.
    Useful for consistent timestamp generation in tests.
    
    Returns:
        Current datetime in UTC timezone
    """
    return datetime.now(timezone.utc)
