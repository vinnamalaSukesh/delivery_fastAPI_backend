import uuid
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from ...services.jwt import getCurrentUserId
from langchain_core.messages import HumanMessage, SystemMessage
from ..state import ChatState, ChatResponse, Coordinates, IntentClassification
from ..nodes.find import discover_sub_graph
from ..nodes.track import track_sub_graph
from ...services.embeddings_model import get_text_embeddings_model
from langgraph.graph import END, START, StateGraph
from typing import Optional
router = APIRouter(prefix="/agent", tags=["Agent"])

class ChatRequest(BaseModel):
    prompt: str
    image: Optional[str] = None
    language: Optional[str] = "en"
    lat: Optional[float] = None
    long: Optional[float] = None
    thread_id: Optional[str] = None

async def classifier_agent(state: ChatState):
    system_prompt = """
        you are a helpful assistant to customers of a delivery application.
        You will be given a prompt and image url optional.
        Classify the user's intent into exactly one of these string values:
        - "discovery": discover/enquiry/compare restaurants, food items, or policies (delivery, return/refund, cancellation)
        - "tracking": order tracking and delivery status updates

        Respond with ONLY a JSON object with exactly two keys:
        - "intent": one of "discovery", "tracking" (exactly this string, lowercase)
        - "response": a short, helpful natural-language reply to the user
        Do not include any other text.
    """

    model = state["llm"].bind(response_format={"type": "json_object"})
    response = await model.ainvoke([SystemMessage(content=system_prompt)] + state["messages"])
    structured = IntentClassification.model_validate_json(response.content)
    return {
        "intent": structured.intent,
        "response": structured.response,
    }

def route_intent(state: ChatState) -> str:
    intent = state.get("intent")
    if intent == "tracking":
        return "tracking_subgraph"
    return "discovery_subgraph"

async def init_chat_graph():
    chat_graph = StateGraph(ChatState)

    chat_graph.add_node("classifier", classifier_agent)
    chat_graph.add_node("discovery_subgraph", discover_sub_graph)
    chat_graph.add_node("tracking_subgraph", track_sub_graph)

    chat_graph.add_edge(START, "classifier")
    chat_graph.add_conditional_edges("classifier", route_intent)

    chat_graph.add_edge("discovery_subgraph", END)
    chat_graph.add_edge("tracking_subgraph", END)

    return chat_graph.compile()

@router.post("/chat", response_model=ChatResponse)
async def chat_with_agent(request: Request, payload: ChatRequest, user = Depends(getCurrentUserId)):
    thread_id = payload.thread_id or str(uuid.uuid4())
    if not request.app.state.chatbot_enabled:
        return ChatResponse(
            intent="discovery",
            reply="The chatbot is temporarily paused because the server doesn't have enough memory to run it right now. Please try again later.",
            thread_id=thread_id,
        )
    if not payload.prompt.strip() and not payload.image:
        return ChatResponse(
            intent="discovery",
            reply="What would you like help with? You can ask about restaurants, menu items, or our policies.",
            thread_id=thread_id,
        )

    coordinates = (
        Coordinates(lat=str(payload.lat), long=str(payload.long))
        if payload.lat is not None and payload.long is not None
        else None
    )
    chat_graph = await init_chat_graph()
    config = {"configurable": {"thread_id": f"user_{user['id'] if user else thread_id}_chat"}}
    initial_input = {
        "messages": [HumanMessage(content=payload.prompt)],
        "image_url": payload.image,
        "coordinates": coordinates,
        # ChatState.user_id is typed str | None, but getCurrentUserId returns a
        # PydanticObjectId - InjectedState validates the whole state against ChatState
        # before every tool call, so an unstringified ObjectId here fails that
        # validation and silently blocks every tool (e.g. track_order) for logged-in users.
        "user_id": str(user["id"]) if user else None,
        "llm": request.app.state.text_model,
        "image_model": request.app.state.image_model,
        "text_embeddings_model": get_text_embeddings_model(),
        # InjectedState validates against the full ChatState TypedDict, so this must be
        # seeded up front - unlike intent/response (set by classifier_agent before any
        # tool runs), nothing sets "results" until a discovery tool itself does, and that
        # tool's own state injection would fail validation first if the key is absent here.
        "results": None,
    }
    res = await chat_graph.ainvoke(initial_input, config=config)
    final_message = res["messages"][-1]
    return ChatResponse(
        intent=res["intent"],
        reply=final_message.content,
        thread_id=thread_id,
        results=res.get("results"),
    )