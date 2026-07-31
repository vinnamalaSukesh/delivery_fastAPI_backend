from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field
from langchain_core.messages import BaseMessage

class ChatRequest(BaseModel):
    prompt: str
    image: Optional[str] = None  # Base64 string or image URL
    language: str = None
    lat: Optional[float] = None
    long: Optional[float] = None
    thread_id: Optional[str] = Field(
        default="default_session",
        description="Session identifier for state persistence"
    )

# Structured output model for Intent Routing
class IntentClassification(BaseModel):
    intent: Literal["find_items", "order_something", "check_status"] = Field(
        description="The classified intent of the user request"
    )
    reasoning: str = Field(description="Brief reason for this intent decision")

class ChatResponse(BaseModel):
    intent: str
    reply: str
    thread_id: str