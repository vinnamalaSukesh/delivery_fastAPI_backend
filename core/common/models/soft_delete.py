from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Optional

from beanie import Document, PydanticObjectId

# True while get() runs, so its internal find_one() doesn't hide soft-deleted rows.
_showing_deleted: ContextVar[bool] = ContextVar("showing_deleted", default=False)


def _unfiltered(method_name: str):
    """Wrap a Document instance method so the soft-delete filter is lifted while it runs.

    save(), replace(), update() ... locate their own row with find_one() before writing.
    With the filter on, a soft-deleted row isn't found, so saving it (e.g. restore())
    would try to insert a second row with the same _id instead of updating it.
    """
    original = getattr(Document, method_name)

    async def wrapper(self, *args, **kwargs):
        token = _showing_deleted.set(True)
        try:
            return await original(self, *args, **kwargs)
        finally:
            _showing_deleted.reset(token)

    wrapper.__name__ = method_name
    return wrapper


class SoftDeleteDocument(Document):
    """Base for documents that must never be hard-deleted.

    Other documents point at these (an order links its address and menu items, reviews
    link menu items, ...), so deleting one for real would break that history. Instead
    `soft_delete()` flags the row, and the query helpers below hide flagged rows by default.

    - find / find_many / find_one / find_all skip deleted rows. Pass `include_deleted=True`
      to see them (e.g. to restore one, or to check a unique value is really free).
    - `get()` is NOT filtered: Beanie resolves `Link`s through `get()`, and an order has to
      keep showing the address / menu item it was placed with after that was deleted. Where
      a deleted row must not be usable, call `get_active()` instead.
    - `delete()` raises, so a stray hard delete fails loudly instead of losing data.
    """

    is_deleted: bool = False
    deleted_at: Optional[datetime] = None
    deleted_by: Optional[PydanticObjectId] = None

    @classmethod
    def _live(cls, args: tuple, include_deleted: bool) -> tuple:
        if include_deleted or _showing_deleted.get():
            return args
        return (*args, {"is_deleted": {"$ne": True}})

    @classmethod
    async def get(cls, *args, **kwargs):
        # Beanie builds get() on top of find_one(), so lift the filter for its duration.
        token = _showing_deleted.set(True)
        try:
            return await super().get(*args, **kwargs)
        finally:
            _showing_deleted.reset(token)

    @classmethod
    def find_many(cls, *args, include_deleted: bool = False, **kwargs):
        return super().find_many(*cls._live(args, include_deleted), **kwargs)

    find = find_many

    @classmethod
    def find_one(cls, *args, include_deleted: bool = False, **kwargs):
        return super().find_one(*cls._live(args, include_deleted), **kwargs)

    @classmethod
    def find_all(cls, include_deleted: bool = False, **kwargs):
        return cls.find_many({}, include_deleted=include_deleted, **kwargs)

    @classmethod
    async def get_active(cls, document_id, **kwargs):
        """Like `get()`, but a soft-deleted document counts as not found."""
        doc = await cls.get(document_id, **kwargs)
        return None if doc is None or doc.is_deleted else doc

    save = _unfiltered("save")
    save_changes = _unfiltered("save_changes")
    replace = _unfiltered("replace")
    update = _unfiltered("update")

    async def soft_delete(self, by: Optional[PydanticObjectId] = None) -> None:
        self.is_deleted = True
        self.deleted_at = datetime.now(timezone.utc)
        self.deleted_by = by
        await self.save()

    async def restore(self) -> None:
        self.is_deleted = False
        self.deleted_at = None
        self.deleted_by = None
        await self.save()

    async def delete(self, *args, **kwargs):
        raise RuntimeError(f"{type(self).__name__} is soft-delete only - call soft_delete() instead of delete().")
