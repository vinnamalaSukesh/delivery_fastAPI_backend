from langchain.tools import tool
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.graph import START, END, StateGraph, MessagesState

track_graph = StateGraph(MessagesState)

@tool
def track_order() -> str:
    """Track the status of the user's order."""
    pass

async def orders_status(state: MessagesState):
    f"""You're a helpful assistant to a delivery users website , so you'll be helping users to track and check status of orders"""
    

track_graph.add_node("orders status", orders_status)
track_graph.add_node("tools", ToolNode([track_order]))

track_graph.add_edge(START, "orders status")
track_graph.add_conditional_edges("orders status", tools_condition)
track_graph.add_edge("tools", "orders status")

track_sub_graph = track_graph.compile()
