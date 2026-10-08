from beanie import Document, Link, PydanticObjectId
from datetime import datetime
from enum import Enum
from typing import Optional
from .auth import User

class AccountType(str, Enum):
    SAVINGS = "savings"
    CURRENT = "current"

class BankDetails(Document):    
    account_holder_name: str
    account_number: str
    bank_name: str
    branch_name: str
    ifsc_code: str 
    
    account_type: AccountType = AccountType.SAVINGS
    upi_id: Optional[str] = None

    is_verified: bool = False
    verified_at: datetime | None = None
    verified_by: Optional[PydanticObjectId] = None  # admin user id, unset until verified

    created_at: datetime
    updated_at: datetime