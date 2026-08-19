from typing import Annotated

import openai
from beanie import PydanticObjectId
from bson import DBRef
from pydantic import Field
from langchain.tools import tool
from langchain_core.tools import InjectedToolCallId
from langchain_core.messages import SystemMessage, ToolMessage, AIMessage
from langgraph.prebuilt import ToolNode, tools_condition, InjectedState
from langgraph.graph import START, END, StateGraph
from langgraph.types import Command

from ...common.models.order import Order, RestaurantOrder, OrderStatus
from ..state import ChatState

TERMINAL_STATUSES = {
    OrderStatus.DELIVERED,
    OrderStatus.CANCELLED,
    OrderStatus.REJECTED,
    OrderStatus.REFUNDED,
    OrderStatus.FAILED,
}
RECENT_ORDERS_LIMIT = 5
NO_USER_MESSAGE = "Please log in to track your orders."
TOOL_ERROR_MESSAGE = "Sorry, I couldn't look up your order just now. Could you try asking again?"


def _handle_track_order_error(e: Exception) -> str:
    """track_order's own body never runs for this - ToolNode raises this before the
    function is entered (typically a tool-call-args validation failure from the LLM).
    Log the real exception server-side since nothing inside track_order gets a chance
    to, and return a safe generic message instead of ToolNode's default dump of raw
    kwargs/validation errors, which would otherwise be relayed to the user verbatim."""
    print(f"[tools:track_order] tool invocation failed: {e}", flush=True)
    return TOOL_ERROR_MESSAGE


async def _delivery_partner_summary(delivery_partner) -> dict | None:
    """delivery_partner comes back resolved via fetch_links=True on the RestaurantOrder
    query, but its own `user` field is still an unresolved Link - fetch that separately
    for the name/phone, same reasoning as find.py's two-step id->doc lookups."""
    if not delivery_partner:
        return None
    partner_user = await delivery_partner.user.fetch()
    return {
        "name": partner_user.name if partner_user else None,
        "phone": partner_user.phone if partner_user else None,
        "vehicle_type": delivery_partner.vehicle_type,
        "rating": delivery_partner.rating or 0.0,
    }


async def _build_order_card(order: Order, sub_order: RestaurantOrder) -> dict:
    return {
        "type": "order",
        "id": str(order.id),
        "restaurant_order_id": str(sub_order.id),
        "restaurant_name": getattr(sub_order.restaurant, "name", None),
        "status": sub_order.status.value,
        "status_label": sub_order.status.value.replace("_", " ").capitalize(),
        "items": [{"name": item.name, "quantity": item.quantity} for item in sub_order.items],
        "total_price": sub_order.total_price,
        "delivery_partner": await _delivery_partner_summary(sub_order.delivery_partner),
        "pickup_time": sub_order.pickup_time.isoformat() if sub_order.pickup_time else None,
        "delivery_time": sub_order.delivery_time.isoformat() if sub_order.delivery_time else None,
        "created_at": order.created_at.isoformat(),
    }


@tool
async def track_order(
    state: Annotated[ChatState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
    order_id: Annotated[str, Field(description="The specific order id the user mentioned, if any. Leave empty to look up their current active order.")] = "",
):
    """Look up the status of the user's order(s). Pass order_id when the user named a
    specific order; otherwise leave it empty to find their current active order."""
    user_id = state.get("user_id")
    print(f"[track_order] called with order_id={order_id!r} user_id={user_id!r}", flush=True)
    if not user_id:
        print("[track_order] no user_id - returning NO_USER_MESSAGE", flush=True)
        return NO_USER_MESSAGE

    user_ref = DBRef("users", PydanticObjectId(user_id))

    if order_id:
        try:
            order = await Order.find_one(Order.id == PydanticObjectId(order_id), Order.user == user_ref)
        except Exception as e:
            print(f"[track_order] invalid order_id={order_id!r}: {e}", flush=True)
            order = None
        if not order:
            print(f"[track_order] order {order_id!r} not found for this user", flush=True)
            return f"Couldn't find an order with id {order_id}."
    else:
        recent_orders = await Order.find(Order.user == user_ref).sort("-created_at").limit(RECENT_ORDERS_LIMIT).to_list()
        print(f"[track_order] no order_id given - found {len(recent_orders)} recent order(s)", flush=True)
        if not recent_orders:
            return "You don't have any orders yet."

        active_orders = [o for o in recent_orders if o.status not in TERMINAL_STATUSES]
        if len(active_orders) == 1:
            order = active_orders[0]
        elif len(active_orders) > 1:
            # Don't guess which one the user means - surface the choice as plain text
            # and let the model ask, same as discover_node leaving disambiguation to the LLM.
            print(f"[track_order] {len(active_orders)} active orders - asking user to disambiguate", flush=True)
            summary = "\n".join(
                f"- Order {o.id}: {o.status.value.replace('_', ' ')}" for o in active_orders
            )
            return f"You have multiple orders in progress. Which one do you mean?\n{summary}"
        else:
            # Nothing active - fall back to the most recent order even though it's terminal,
            # so "where's my order" still gets an answer instead of a dead end.
            order = recent_orders[0]

    try:
        sub_orders = await RestaurantOrder.find(
            RestaurantOrder.order == DBRef("orders", PydanticObjectId(order.id)),
        ).to_list()
        print(f"[track_order] order={order.id} has {len(sub_orders)} restaurant sub-order(s)", flush=True)
        if not sub_orders:
            return f"Order {order.id} doesn't have any restaurant details yet."
        # fetch_links=True on the find() itself silently drops every row here - combining a
        # filter on a Link field (RestaurantOrder.order) with fetch_links's $lookup-based
        # aggregation pipeline returns zero matches in this beanie version. Fetch links
        # per-document afterward instead.
        for sub in sub_orders:
            await sub.fetch_all_links()

        cards = [await _build_order_card(order, sub) for sub in sub_orders]
    except Exception as e:
        print(f"[track_order] failed building order card for order={order.id}: {e}", flush=True)
        return f"Order {order.id} was found, but something went wrong while loading its details. Please try again shortly."

    return Command(update={
        "results": cards,
        "messages": [ToolMessage(content=str(cards), name="track_order", tool_call_id=tool_call_id)],
    })


TRACK_SYSTEM_PROMPT = """
    You are a helpful assistant to customers of a delivery application, helping them
    track the status and delivery progress of their orders.

    Use `track_order` to look up order status - pass the specific order id if the user
    named one, otherwise leave it empty to find their current active order.

    When writing your final reply after the tool has run: the order's status, items, and
    delivery partner details are already shown to the user as a card - do NOT restate those
    fields. If the user asked a specific question (e.g. "how much longer", "who's delivering
    it"), answer that directly and concisely. Otherwise, write one short sentence about
    the order's current status. If the tool asked a clarifying question (e.g. multiple
    orders in progress) or reported a problem (not found, no orders, not logged in),
    relay that to the user plainly instead of inventing status details.
"""

FIRST_PASS_NOTE = (
    "\n\nYou MUST call track_order right now - every tracking request needs the tool's "
    "lookup, there is no valid case where you can answer this turn without calling it first."
)


async def orders_status(state: ChatState):
    """Routes the user's tracking request to track_order, then answers using its result."""
    has_tool_result = any(isinstance(m, ToolMessage) for m in state["messages"])
    # Only one tool exists and one lookup is always enough to answer - unlike discover_node's
    # multi-round budget, force the call up front then finalize as soon as it comes back.
    tool_choice = "none" if has_tool_result else "required"
    print(f"[orders_status] called with has_tool_result={has_tool_result!r} tool_choice={tool_choice!r}", flush=True)

    model = state["llm"].bind_tools([track_order], tool_choice=tool_choice)
    system_prompt = TRACK_SYSTEM_PROMPT + (FIRST_PASS_NOTE if tool_choice == "required" else "")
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
            print(f"[orders_status] tool_use_failed on attempt {attempt + 1}, retrying...", flush=True)
            response = None
            continue

        if tool_choice == "required" and not response.tool_calls:
            print(f"[orders_status] tool_choice=required ignored on attempt {attempt + 1}, retrying...", flush=True)
            response = None
            continue

        # The local model occasionally fails to use structured tool-calling and instead
        # dumps its attempted call as plain text.
        if response.content and '"name":' in response.content and '"arguments":' in response.content and not response.tool_calls:
            print(f"[orders_status] malformed tool-call text leak on attempt {attempt + 1}, retrying...", flush=True)
            response = None
            continue

        if response.content or response.tool_calls:
            print(f"[orders_status] resolved on attempt {attempt + 1}: tool_calls={bool(response.tool_calls)!r}", flush=True)
            return {"messages": [response]}

        print(f"[orders_status] blank finalization on attempt {attempt + 1}, retrying...", flush=True)

    print("[orders_status] exhausted all retry attempts - returning empty fallback", flush=True)
    return {"messages": [response or AIMessage(content="")]}


CARD_CONTENT_PREFIX = "[{'type': 'order'"


def route_after_tools(state: ChatState) -> str:
    """Every non-card return from track_order (not logged in, no orders, multiple
    orders, not found, load error) is already the exact user-facing text - relay it
    verbatim instead of routing back through orders_status. Weaker/local models tend to
    mangle a "just repeat this" finalize turn into vague filler (e.g. dropping the
    multi-order disambiguation list entirely), so only the actual order-card result
    needs an LLM-authored sentence."""
    last = state["messages"][-1]
    if isinstance(last, ToolMessage) and not last.content.startswith(CARD_CONTENT_PREFIX):
        print("[route_after_tools] plain tool message - relaying verbatim", flush=True)
        return "relay"
    print("[route_after_tools] routing back to orders_status", flush=True)
    return "orders_status"


async def finalize_relay(state: ChatState):
    last = state["messages"][-1]
    print("[finalize_relay] emitting tool message verbatim", flush=True)
    return {"messages": [AIMessage(content=last.content)]}


track_graph = StateGraph(ChatState)

track_graph.add_node("orders_status", orders_status)
track_graph.add_node("tools", ToolNode([track_order], handle_tool_errors=_handle_track_order_error))
track_graph.add_node("relay", finalize_relay)

track_graph.add_edge(START, "orders_status")
track_graph.add_conditional_edges("orders_status", tools_condition)
track_graph.add_conditional_edges("tools", route_after_tools, {"orders_status": "orders_status", "relay": "relay"})
track_graph.add_edge("relay", END)

track_sub_graph = track_graph.compile()