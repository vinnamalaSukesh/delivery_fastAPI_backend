from beanie import Document, PydanticObjectId
from pymongo import IndexModel, ASCENDING, DESCENDING
from typing import Optional
from datetime import datetime

class AuditLog(Document):
    actor_id: PydanticObjectId
    actor_name: Optional[str] = None
    actor_role: str
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    description: str
    created_at: datetime

    class Settings:
        name = "audit_logs"
        indexes = [
            IndexModel([("entity_type", ASCENDING), ("entity_id", ASCENDING)]),
            IndexModel([("actor_id", ASCENDING)]),
            IndexModel([("created_at", DESCENDING)]),
        ]
