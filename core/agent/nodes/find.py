import base64
import httpx
import openai
from typing import Annotated
from beanie import PydanticObjectId
from pydantic import BaseModel, Field
from langchain.tools import tool
from langchain.agents import create_agent
from langchain_core.tools import InjectedToolCallId
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage, AIMessage
from langgraph.prebuilt import ToolNode, tools_condition, InjectedState
from langgraph.graph import START, END, StateGraph
from langgraph.types import Command

from ...food.models.restaurant import Restaurant
from ...food.models.menu import MenuItem
from ...common.models.store import VerificationStatus
from ..state import ChatState
from ...services.vectorDB import get_vector_client

NEARBY_RADIUS_METERS = 5000
MAX_TOOL_ROUNDS = 2
LOCATION_REQUIRED_MESSAGE = "To show results near you, please enable location access in the app and try again."


def _parse_coordinates(coordinates) -> tuple[float, float] | None:
    """Coordinates.lat/long are typed as plain str (see state.py), so garbage values
    pass request validation - guard the float() conversion instead of letting it crash
    the request deep inside a tool call."""
    if not coordinates:
        return None
    try:
        return float(coordinates.lat), float(coordinates.long)
    except (TypeError, ValueError):
        print(f"[_parse_coordinates] invalid coordinates lat={coordinates.lat!r} long={coordinates.long!r}", flush=True)
        return None


async def filter_restaurants(
    coordinates=None,
    query: str = "",
    cuisine: str = "",
    is_pure_veg: bool = False,
    is_open_only: bool = True,
    table_booking_allowed: bool = False,
    take_away_allowed: bool = False,
) -> list[str]:
    """Shared restaurant-level Mongo filter, used by both search_restaurants (to find
    matching restaurants directly) and search_menu_items (to scope a menu-item search to
    restaurants meeting these constraints) - so filters like diet/booking/takeaway/location
    are applied as real DB filters instead of left to embedding-similarity guesswork.
    Each filter is applied only when truthy; returns matching restaurant id strings."""
    print(
        f"[filter_restaurants] called with coordinates={coordinates!r} query={query!r} cuisine={cuisine!r} "
        f"is_pure_veg={is_pure_veg!r} is_open_only={is_open_only!r} "
        f"table_booking_allowed={table_booking_allowed!r} take_away_allowed={take_away_allowed!r}",
        flush=True,
    )
    conditions = [Restaurant.status == VerificationStatus.APPROVED]

    if is_open_only:
        conditions.append(Restaurant.is_open == True)
    if is_pure_veg:
        conditions.append(Restaurant.is_pure_veg == True)
    if table_booking_allowed:
        conditions.append(Restaurant.allow_table_booking == True)
    if take_away_allowed:
        conditions.append(Restaurant.allow_take_away == True)
    if cuisine:
        conditions.append({"cuisine_types": {"$regex": cuisine, "$options": "i"}})
    parsed_coords = _parse_coordinates(coordinates)
    if parsed_coords:
        lat, long = parsed_coords
        conditions.append({
            "location_coordinates": {
                "$near": {
                    "$geometry": {
                        "type": "Point",
                        "coordinates": [long, lat]
                    },
                    "$maxDistance": NEARBY_RADIUS_METERS
                }
            }
        })
    if query:
        conditions.append({
            "$or": [
                {"name": {"$regex": query, "$options": "i"}},
                {"description": {"$regex": query, "$options": "i"}},
                {"search_tags": {"$regex": query, "$options": "i"}}
            ]
        })

    restaurants = await Restaurant.find(*conditions).to_list()
    id_list = [str(r.id) for r in restaurants]
    print(f"[filter_restaurants] matched {len(id_list)} restaurant(s)", flush=True)
    return id_list


def _get_last_human_message_content(state: ChatState) -> str:
    """Traverses backward to find the actual prompt sent by the user, skipping
    the AI's own tool-call message that gets appended before this tool runs."""
    print(f"[_get_last_human_message_content] scanning {len(state.get('messages', []))} message(s)", flush=True)
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage) and message.content:
            if isinstance(message.content, str):
                print(f"[_get_last_human_message_content] found str content={message.content!r}", flush=True)
                return message.content
            elif isinstance(message.content, list):
                for item in message.content:
                    if isinstance(item, dict) and item.get("type") == "text":
                        print(f"[_get_last_human_message_content] found list content text={item.get('text', '')!r}", flush=True)
                        return item.get("text", "")
    print("[_get_last_human_message_content] no HumanMessage content found, returning ''", flush=True)
    return ""


@tool
async def search_restaurants(
    state: Annotated[ChatState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
    query: Annotated[str, Field(description="Specific keywords to match against restaurant name, description, or search tags, e.g. a dish or restaurant name the user mentioned. Do NOT set this for dish/food items or generic/location-only requests like 'near me' - leave it as an empty string in that case.")] = "",
    cuisine: Annotated[str, Field(description="Cuisine type filter like 'Indian', 'Italian', 'Chinese', etc. Leave as an empty string if not specified.")] = "",
    is_pure_veg: Annotated[bool, Field(description="Set True if user explicitly wants pure vegetarian restaurants only.")] = False,
    is_open_only: Annotated[bool, Field(description="Filter for currently open restaurants.")] = True,
    wants_nearby: Annotated[bool, Field(description="Set True if the user explicitly asked for restaurants 'near me', 'nearby', 'around here', etc. - i.e. proximity is required, not just a generic browse.")] = False,
    limit: Annotated[int, Field(description="Maximum number of restaurants to return.")] = 5,
):
    """Search for verified restaurants based on query keywords, cuisine types, dietary preference, open status, or nearby location.
    first filter the restaurants based on the query and other filters in MongoDB, then use vector search to rank the results based on semantic similarity to the query.
    """
    coordinates = state.get("coordinates")
    if wants_nearby and not _parse_coordinates(coordinates):
        # Don't silently ignore "near me" and return non-local results as if they were nearby -
        # this also catches present-but-malformed coordinates, not just missing ones.
        print("[search_restaurants] wants_nearby=True but no usable coordinates - returning LOCATION_REQUIRED_MESSAGE", flush=True)
        return LOCATION_REQUIRED_MESSAGE

    print(
        f"[search_restaurants] called with query={query!r} cuisine={cuisine!r} "
        f"is_pure_veg={is_pure_veg!r} is_open_only={is_open_only!r} wants_nearby={wants_nearby!r} limit={limit!r} "
        f"coordinates={coordinates!r}",
        flush=True,
    )
    id_list = await filter_restaurants(
        coordinates=coordinates,
        query=query,
        cuisine=cuisine,
        is_pure_veg=is_pure_veg,
        is_open_only=is_open_only,
    )
    print(f"[search_restaurants] mongo match count={len(id_list)}", flush=True)
    if not id_list:
        print("[search_restaurants] no mongo matches - returning early", flush=True)
        return "No restaurants found matching the given criteria."

    # Fetched once for both the "top rated" sort (embeddings don't encode rating - see
    # format_restaurant_for_embedding) and for building the result cards below, since
    # the qdrant payload only carries mongo_id/name, not the display fields the frontend needs.
    restaurant_docs = await Restaurant.find({"_id": {"$in": [PydanticObjectId(i) for i in id_list]}}).to_list()
    restaurant_by_id = {str(r.id): r for r in restaurant_docs}
    vector_query = query or "top rated popular highly reviewed restaurant"

    client = get_vector_client()
    embeddings_model = state["text_embeddings_model"]
    vector = await embeddings_model.aembed_query(vector_query)
    results = await client.query_points(
        collection_name="restaurants",
        query=vector,
        limit=limit,
        query_filter={"must": [{"key": "mongo_id", "match": {"any": id_list}}]}
    )
    if not results.points:
        print("[search_restaurants] no vector matches - returning early", flush=True)
        return "No restaurants found matching the given criteria."
    candidates = [{"score": p.score, **p.payload} for p in results.points]
    if not query:
        candidates.sort(
            key=lambda c: getattr(restaurant_by_id.get(c.get("mongo_id", "")), "rating", 0.0) or 0.0,
            reverse=True,
        )

    cards = []
    for c in candidates:
        r = restaurant_by_id.get(c.get("mongo_id", ""))
        if not r:
            continue
        cards.append({
            "type": "restaurant",
            "id": str(r.id),
            "name": r.name,
            "cuisine_types": r.cuisine_types,
            "is_pure_veg": r.is_pure_veg,
            "rating": r.rating or 0.0,
            "review_count": r.review_count or 0,
            "allow_table_booking": bool(r.allow_table_booking),
            "opening_time": r.opening_time,
            "closing_time": r.closing_time,
            "full_address": r.full_address,
            "cover_image": r.cover_image,
        })
    print(f"[search_restaurants] returning {len(candidates)} candidate(s)", flush=True)
    return Command(update={
        "results": cards,
        # name= must match the tool's own name - discover_node's location nudge (see
        # last_tool_message.name check below) relies on it, same as ToolNode's own
        # auto-wrapping would have set for a plain (non-Command) return.
        "messages": [ToolMessage(content=str(candidates), name="search_restaurants", tool_call_id=tool_call_id)],
    })

class MenuSearchQuery(BaseModel):
    query: str = Field(description="Concise search phrase describing the dish, ingredients, or cuisine to look up in the menu vector DB.")
async def _fetch_image_as_data_url(image_url: str) -> str | None:
    """The local vision model rejects remote image URLs outright ('image URLs are not
    currently supported, please use base64 encoded data instead') - fetch and inline it."""
    print(f"[_fetch_image_as_data_url] fetching {image_url!r}", flush=True)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(image_url)
            resp.raise_for_status()
        content_type = resp.headers.get("content-type", "image/jpeg").split(";")[0]
        encoded = base64.b64encode(resp.content).decode("utf-8")
        print(f"[_fetch_image_as_data_url] fetched {len(resp.content)} bytes, content_type={content_type!r}", flush=True)
        return f"data:{content_type};base64,{encoded}"
    except Exception as e:
        print(f"[_fetch_image_as_data_url] failed to fetch/encode {image_url!r}: {e}", flush=True)
        return None

async def _resolve_menu_search_query(state: ChatState, query: str = "") -> str:
    """Turn the model-supplied query (or, failing that, the user's actual prompt)
    plus an optional attached image into a single search phrase."""
    print(f"[_resolve_menu_search_query] called with query={query!r}", flush=True)
    last_user_message = query or _get_last_human_message_content(state)

    image_url = state.get("image_url")
    if not image_url:
        print(f"[_resolve_menu_search_query] no image_url - using text only: {last_user_message!r}", flush=True)
        return last_user_message

    data_url = await _fetch_image_as_data_url(image_url)
    if not data_url:
        # Couldn't fetch/encode the image - fall back to text-only rather than failing the request.
        print(f"[_resolve_menu_search_query] image fetch failed - falling back to text only: {last_user_message!r}", flush=True)
        return last_user_message

    try:
        # Groq's models don't support json_schema response_format, and langchain's
        # tool-call-based structured output fallback is unreliable for them - use plain
        # json_object mode and parse manually instead.
        model = state["image_model"].bind(response_format={"type": "json_object"})
        response = await model.ainvoke([
            SystemMessage(content=(
                "You are given a user's message and an attached image of food. "
                "Produce a concise search phrase for semantic search against a menu database. "
                "Describe ONLY the food item itself - color, texture, shape, cooking method "
                "(fried/steamed/grilled/baked), and any visible accompaniments or garnish - "
                "not just your best guess at the specific dish name. Include a tentative dish "
                "name if you recognize one, but lead with the visual description: if the name "
                "guess is wrong, accurate visual details still give the search something to match on. "
                "Ignore the serving context entirely - the plate, banana leaf, bowl, tray, table, "
                "or any other background/surface it's presented on is never part of the dish. "
                "Combine this with what's visible in the image and what the user wrote. "
                'Respond with ONLY a JSON object with exactly one key: "query".'
            )),
            HumanMessage(content=[
                {"type": "text", "text": last_user_message},
                {"type": "image_url", "image_url": {"url": data_url}},
            ]),
        ])
        resolved = MenuSearchQuery.model_validate_json(response.content).query
        print(f"[_resolve_menu_search_query] resolved from image: {resolved!r}", flush=True)
        return resolved
    except Exception as e:
        print(f"[_resolve_menu_search_query] image analysis failed: {e}", flush=True)
        return last_user_message

@tool
async def search_menu_items(
    state: Annotated[ChatState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
    query: Annotated[str, Field(description="Name of the dish, food item, flavor, ingredient, or dietary request, e.g. 'biryani', 'spicy food', 'gluten free'. Leave empty to fall back to the user's raw message (e.g. when there's only an attached image).")] = "",
    wants_nearby: Annotated[bool, Field(description="Set True if the user explicitly asked for this dish/item 'near me', 'nearby', 'around here', etc. - i.e. proximity is required, not just a generic browse.")] = False,
):
    """Search for menu items matching the user's query. Handles a plain text query as well as a query with an attached image.
    When wants_nearby is set, results are restricted to restaurants within a 5km radius."""
    print(f"[search_menu_items] called with query={query!r} wants_nearby={wants_nearby!r}", flush=True)
    coordinates = state.get("coordinates")
    if wants_nearby and not _parse_coordinates(coordinates):
        # Don't silently ignore "near me" and return items from restaurants anywhere in the city -
        # this also catches present-but-malformed coordinates, not just missing ones.
        print("[search_menu_items] wants_nearby=True but no usable coordinates - returning LOCATION_REQUIRED_MESSAGE", flush=True)
        return LOCATION_REQUIRED_MESSAGE

    search_query = await _resolve_menu_search_query(state, query)
    print(f"[search_menu_items] resolved search_query={search_query!r} wants_nearby={wants_nearby!r}", flush=True)

    qdrant_filter = None
    if wants_nearby:
        nearby_ids = await filter_restaurants(coordinates=coordinates, is_open_only=True)
        print(f"[search_menu_items] nearby restaurant count={len(nearby_ids)}", flush=True)
        if not nearby_ids:
            print("[search_menu_items] no nearby restaurants - returning early", flush=True)
            return "No restaurants offering menu items were found near you."
        qdrant_filter = {"must": [{"key": "restaurant_id", "match": {"any": nearby_ids}}]}

    embeddings_model = state["text_embeddings_model"]
    vector = await embeddings_model.aembed_query(search_query)
    client = get_vector_client()
    results = await client.query_points(
        collection_name="menu_items",
        query=vector,
        limit=5,
        **({"query_filter": qdrant_filter} if qdrant_filter else {}),
    )
    candidates = [{"score": p.score, **p.payload} for p in results.points]
    print(f"[search_menu_items] candidate count={len(candidates)}", flush=True)

    # The qdrant payload only carries mongo_id/name/restaurant_id/category - fetch the
    # actual documents for the display fields (price, spice level, images, ...) the
    # frontend's MenuItemCard needs, same reasoning as search_restaurants above.
    item_ids = [c["mongo_id"] for c in candidates if c.get("mongo_id")]
    item_by_id = {}
    if item_ids:
        item_docs = await MenuItem.find(
            {"_id": {"$in": [PydanticObjectId(i) for i in item_ids]}}, fetch_links=True
        ).to_list()
        item_by_id = {str(item.id): item for item in item_docs}

    cards = []
    for c in candidates:
        item = item_by_id.get(c.get("mongo_id", ""))
        if not item:
            continue
        cards.append({
            "type": "menu_item",
            "id": str(item.id),
            "name": item.name,
            "restaurant_id": str(item.restaurant.id) if item.restaurant else c.get("restaurant_id", ""),
            "restaurant_name": item.restaurant.name if item.restaurant else None,
            "price": item.min_price,
            "spice_level": item.spice_level.value,
            "is_veg": item.is_veg,
            "is_contains_egg": item.is_contains_egg,
            "rating": item.rating or 0.0,
            "images": item.images or [],
        })

    responder = create_agent(
        model=state["llm"],
        system_prompt=(
            "You are a helpful assistant to customers of a delivery application. "
            "Using only the candidate menu items provided, answer the user's question. "
            "The matching items are already shown to the user as cards with name, restaurant, price, and rating - "
            "do NOT restate those fields or list the items out one by one. Instead: if the user asked a specific "
            "question (e.g. about an ingredient, dietary attribute, or spice level), answer that question directly "
            "and concisely in a sentence or two. Otherwise, write a single short intro sentence about what was found. "
            "If nothing matches well, say so instead of inventing items. "
            "Never claim an attribute (e.g. nutrition, protein, allergens, gluten-free status) unless it's explicitly present in the candidate data - say it isn't tracked instead of guessing from price, rating, or category."
        ),
    )
    res = await responder.ainvoke({
        "messages": state["messages"] + [HumanMessage(content=f"Candidate menu items: {candidates}")]
    })
    final_content = res["messages"][-1].content
    print(f"[search_menu_items] responder final content length={len(final_content)}", flush=True)
    return Command(update={
        "results": cards,
        "messages": [ToolMessage(content=final_content, name="search_menu_items", tool_call_id=tool_call_id)],
    })

@tool
async def policy_query(state: Annotated[ChatState, InjectedState]):
    """Provide relevant information about delivery, return/refund, and cancellation policies."""
    system_prompt = """
        You are a helpful assistant to customers of a delivery application.
        You will be given a prompt.
        Your task is to provide relevant information about delivery, return/refund, and cancellation policies,
        using only the retrieved policy excerpts provided to you.
    """
    client = get_vector_client()
    embeddings_model = state["text_embeddings_model"]
    query_text = _get_last_human_message_content(state)
    print(f"[policy_query] called with query={query_text!r}", flush=True)
    vector = await embeddings_model.aembed_query(query_text)
    results = await client.query_points(
        collection_name="policies",
        query=vector,
        limit=5,
    )
    candidates = [{"score": p.score, **p.payload} for p in results.points]
    print(f"[policy_query] candidate count={len(candidates)}", flush=True)

    policy_agent = create_agent(
        model=state["llm"],
        system_prompt=system_prompt,
    )
    res = await policy_agent.ainvoke({
        "messages": state["messages"] + [HumanMessage(content=f"Retrieved policy excerpts: {candidates}")]
    })
    final_content = res["messages"][-1].content
    print(f"[policy_query] final content length={len(final_content)}", flush=True)
    return final_content

DISCOVER_SYSTEM_PROMPT = """
    You are a helpful assistant to customers of a delivery application.
    You will be given a prompt and, optionally, an attached image.

    Tool selection rules:
    1) `search_menu_items` - choose this whenever the user names a specific dish, food item, flavor, ingredient, or dietary request (e.g. "paneer", "biryani", "spicy food", "gluten free"), even if that item also implies a cuisine or diet. This ALSO applies when the user asks to browse by menu category or course - e.g. "starters", "desserts", "sides", "main course", "beverages" - since that's still a menu-item request, just without a specific dish name. Named dish/ingredient/category ALWAYS wins over `search_restaurants`.
    2) `search_restaurants` - choose this ONLY when the user is asking about whole restaurants, dining places, or a location/open-status search with no specific dish or category named (e.g. "Italian restaurants near me", "places open now").
    3) `policy_query` - the user is asking about delivery, return/refund, or cancellation policies.

    When writing your final reply after a search tool has run: the matching restaurants/items are already
    shown to the user as visual cards with name, cuisine or price, and rating - do NOT restate those fields
    or list the results out one by one. If the user asked a specific question (an attribute, a comparison,
    "is X near me", etc.), answer that question directly and concisely. Otherwise, write one short intro
    sentence about what was found.
"""

FIRST_PASS_NOTE = (
    "\n\nYou MUST call exactly one of the three tools above right now - every discovery request "
    "concerns one of them, including generic category browsing (starters, desserts, sides, etc.). "
    "There is no valid case where none of them apply, so never answer directly on this turn."
)

IMAGE_ATTACHED_NOTE = (
    "\n\nThe user has attached an image of food. Even if the message text alone is vague "
    "(e.g. 'what is this', 'can I get this'), you MUST call `search_menu_items` - it resolves "
    "the dish from the image itself, so you don't need to identify it from the text."
)

async def discover_node(state: ChatState):
    """Routes the user's discover/enquiry request to search_restaurants, search_menu_items, or policy_query - or answers directly."""
    # Before any tool has run, force a tool call - the discover subgraph only handles
    # discovery-intent requests, which always concern one of these three tools, and
    # leaving tool choice to "auto" here lets the model take a "just answer directly"
    # path it sometimes fails to follow through on, producing a blank response.
    tool_result_count = sum(1 for m in state["messages"] if isinstance(m, ToolMessage))
    has_tool_result = tool_result_count > 0
    if not has_tool_result:
        tool_choice = "required"
    elif tool_result_count >= MAX_TOOL_ROUNDS:
        # tool_choice="auto" leaves the model free to keep re-calling a tool indefinitely
        # instead of answering with what it already has - seen in practice spiraling
        # 10+ rounds deep on the same query. Force a finalize past this many rounds.
        tool_choice = "none"
    else:
        tool_choice = "auto"
    print(
        f"[discover_node] called with has_tool_result={has_tool_result!r} tool_choice={tool_choice!r} "
        f"tool_result_count={tool_result_count!r} image_url_present={bool(state.get('image_url'))!r} "
        f"message_count={len(state['messages'])!r}",
        flush=True,
    )
    model = state["llm"].bind_tools(
        [search_restaurants, search_menu_items, policy_query],
        tool_choice=tool_choice,
        parallel_tool_calls=False,
    )
    system_prompt = DISCOVER_SYSTEM_PROMPT
    if tool_choice == "required":
        system_prompt += FIRST_PASS_NOTE
    if state.get("image_url"):
        system_prompt += IMAGE_ATTACHED_NOTE
    messages = [SystemMessage(content=system_prompt)] + state["messages"]

    response = None
    for attempt in range(3):
        try:
            response = await model.ainvoke(messages)
        except openai.BadRequestError as e:
            if getattr(e, "code", None) != "tool_use_failed":
                raise
            # Groq/Llama tool-calling occasionally emits malformed function-call syntax;
            # a retry is usually enough since generation is non-deterministic.
            print(f"[discover_node] tool_use_failed on attempt {attempt + 1}, retrying...", flush=True)
            response = None
            continue

        # tool_choice="required" isn't always honored - the model sometimes just answers
        # in plain text anyway instead of attempting a tool call at all.
        if tool_choice == "required" and not response.tool_calls:
            print(f"[discover_node] tool_choice=required ignored on attempt {attempt + 1}, retrying...", flush=True)
            response = None
            continue

        # The local model occasionally fails to use structured tool-calling and instead
        # dumps its attempted call as plain text, e.g. '{"name": "policy_query", "arguments": {}}'.
        if response.content and '"name":' in response.content and '"arguments":' in response.content and not response.tool_calls:
            print(f"[discover_node] malformed tool-call text leak on attempt {attempt + 1}, retrying...", flush=True)
            response = None
            continue

        if response.content or response.tool_calls:
            if response.content and not response.tool_calls and not state.get("coordinates"):
                # A restaurant browse with no location on file and no explicit "near me" ask
                # (that case short-circuits via LOCATION_REQUIRED_MESSAGE before reaching here) -
                # nudge toward sharing location instead of relying on the model to remember to.
                tool_messages = [m for m in state["messages"] if isinstance(m, ToolMessage)]
                last_tool_message = tool_messages[-1] if tool_messages else None
                if (
                    last_tool_message is not None
                    and last_tool_message.name == "search_restaurants"
                    and last_tool_message.content != LOCATION_REQUIRED_MESSAGE
                ):
                    response = AIMessage(content=response.content.rstrip() + "\n\nWant to find restaurants in your location?")
            tool_call_names = [tc["name"] for tc in response.tool_calls] if response.tool_calls else []
            print(
                f"[discover_node] resolved on attempt {attempt + 1}: tool_calls={tool_call_names!r} "
                f"content_length={len(response.content or '')!r}",
                flush=True,
            )
            return {"messages": [response]}

        # Occasionally comes back with a blank finalization for the same reason - retry.
        print(f"[discover_node] blank finalization on attempt {attempt + 1}, retrying...", flush=True)

    print("[discover_node] exhausted all retry attempts - returning empty fallback", flush=True)
    return {"messages": [response or AIMessage(content="")]}


def route_after_tools(state: ChatState) -> str:
    """The location-permission message is a fixed string, not something that needs an
    LLM to phrase - skip discover_node's finalization pass (and its failure modes) entirely."""
    last = state["messages"][-1]
    if isinstance(last, ToolMessage) and last.content == LOCATION_REQUIRED_MESSAGE:
        print("[route_after_tools] LOCATION_REQUIRED_MESSAGE detected - routing to location_required", flush=True)
        return "location_required"
    print("[route_after_tools] routing back to agent", flush=True)
    return "agent"


async def finalize_location_required(state: ChatState):
    print("[finalize_location_required] emitting fixed location-required message", flush=True)
    return {"messages": [AIMessage(content=LOCATION_REQUIRED_MESSAGE)]}


discover_graph = StateGraph(ChatState)

discover_graph.add_node("agent", discover_node)
discover_graph.add_node("tools", ToolNode([search_restaurants, search_menu_items, policy_query]))
discover_graph.add_node("location_required", finalize_location_required)

discover_graph.add_edge(START, "agent")
discover_graph.add_conditional_edges("agent", tools_condition)
discover_graph.add_conditional_edges("tools", route_after_tools, {"agent": "agent", "location_required": "location_required"})
discover_graph.add_edge("location_required", END)

discover_sub_graph = discover_graph.compile()
