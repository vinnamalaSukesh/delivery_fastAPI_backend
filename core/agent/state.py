from pydantic import BaseModel
from langgraph.graph import MessagesState

class Coordinates(BaseModel):
    lat: str
    long: str

class IntentClassification(BaseModel):
    """Shape the classifier LLM itself is prompted to emit - kept separate from
    ChatResponse since that one now describes the API's outward contract instead."""
    intent: str
    response: str

class ChatResponse(BaseModel):
    intent: str
    reply: str
    thread_id: str
    results: list[dict] | None = None


class ChatState(MessagesState):
    llm: object
    image_model: object
    text_embeddings_model: object
    user_id: str | None
    image_url: str | None
    coordinates: Coordinates | None
    intent: str | None
    response: str | None
    results: list[dict] | None