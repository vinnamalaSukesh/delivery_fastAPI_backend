from fastapi import APIRouter, Depends, Request
from ...services.jwt import getCurrentUserId
from ..schemas.entry import ChatRequest, ChatResponse, IntentClassification
from ..services.language import get_language_name
from ..services.image_identification import identify_dish_from_image
from ..services.tools import find_restaurant_menu
from langchain_core.tools import tool
from langchain.agents import create_agent
router = APIRouter()

@tool
def add_cart_place_order():
    """Add item(s) to the customer's cart or place/modify their order."""
    return f"This is a mock tool to replicate tool to add items to cart or place an order"

@tool
def find_order_details():
    """Look up the status or details of the customer's current or past orders."""
    return f"This is a mock tool to replicate tool to find status or details of previous orders"

@router.post('/chat')
async def ai_assistant(request: Request, payload: ChatRequest, user = Depends(getCurrentUserId)):
    language_instruction = ""
    language_name = get_language_name(payload.language)
    if language_name:
        language_instruction = f"""

        Language:
        - The customer's messages will be in {language_name}. Understand them in
          that language.
        - Always reply to the customer in {language_name}.
        - Do NOT translate restaurant names or menu item names - keep them exactly
          as stored (they must still match the catalog for search and ordering to
          work). Translate everything else (descriptions, categories, your own
          replies) into {language_name}.
        """

    system_prompt = f"""
        You are a delivery app AI assistant that helps customers order food.

        Your job is to read the customer's message and classify it into exactly one
        of the following intents:

        1. "find_items" - the customer wants to discover restaurants or menu items.
           Examples: "find me some biryani near me", "show pizza places open now",
           "any pure veg restaurants nearby", "what desserts does XYZ have".

        2. "order_something" - the customer wants to add item(s) to their cart or
           place/modify an order.
           Examples: "add 2 margherita pizzas to my cart", "order the same as last
           time", "remove the fries from my cart", "place my order", "checkout now".

        3. "check_status" - the customer is asking about an existing or past order.
           Examples: "where is my order", "when will my food arrive", "show my last
           3 orders", "did my order get delivered", "cancel my current order".

        Rules:
        - Always choose exactly one intent, even if the message is ambiguous - pick
          the closest match.
        - Base the decision only on what the customer is trying to do, not on
          restaurant/menu names mentioned in the message.
        - Keep your reasoning brief (one short sentence) explaining why you picked
          that intent.
        - Do not answer the customer's request yourself here; your only job is to
          classify the intent so the app can route it to the right flow.
    """ + language_instruction

    user_content = payload.prompt
    if payload.image:
        dish_description = await identify_dish_from_image(request.app.state.llm, payload.image)
        if dish_description:
            user_content = (
                f"{payload.prompt}\n\n"
                f"(The customer also attached a photo. It appears to show: {dish_description})"
            )

    agent = create_agent(
        model=request.app.state.chat_model,
        tools=[find_restaurant_menu, add_cart_place_order, find_order_details],
        system_prompt=system_prompt,
        response_format=IntentClassification,
    )

    result = await agent.ainvoke(
        {"messages": [{"role": "user", "content": user_content}]},
        config={"configurable": {
            "vector_db": request.app.state.vector_db,
            "embedding_model": request.app.state.embedding_model,
            "lat": payload.lat,
            "long": payload.long,
        }},
    )
    reply = result["messages"][-1].content
    intent = result["structured_response"].intent

    return ChatResponse(intent=intent, reply=reply, thread_id=payload.thread_id)
