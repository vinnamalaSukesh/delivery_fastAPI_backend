
from pymongo import ReturnDocument
from ..database import get_db

async def get_next_sequence_id(counter_name: str) -> int:
    db = get_db()
    collection = db["global_counters"]
    result = await collection.find_one_and_update(
        {"_id": "global_counters"},
        {"$inc": {counter_name: 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER
    )
    return result[counter_name]