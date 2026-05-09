import sqlite3
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver

from agent.state import LeadState
from agent.nodes import (
    prospector,
    process_next,
    deep_researcher,
    entity_extractor,
    linkedin_fallback,
    enrichment_tool,
    save_to_db,
    human_approval_node
)

# ----------------- GRAPH ROUTING -----------------
def route_extraction(state: LeadState):
    lead = state["current_lead"]
    if not lead.get("lead_name") and state["retry_count"] < 1:
        return "linkedin_fallback"
    return "enrichment_tool"

def route_next(state: LeadState):
    if not state.get("current_lead"):
        return END
    return "deep_researcher"

# ----------------- BUILD GRAPH -----------------
builder = StateGraph(LeadState)

builder.add_node("prospector", prospector)
builder.add_node("process_next", process_next)
builder.add_node("deep_researcher", deep_researcher)
builder.add_node("entity_extractor", entity_extractor)
builder.add_node("linkedin_fallback", linkedin_fallback)
builder.add_node("enrichment_tool", enrichment_tool)
builder.add_node("save_to_db", save_to_db)
builder.add_node("human_approval_node", human_approval_node)

builder.set_entry_point("prospector")
builder.add_edge("prospector", "process_next")

builder.add_conditional_edges("process_next", route_next, {
    END: END,
    "deep_researcher": "deep_researcher"
})

builder.add_edge("deep_researcher", "entity_extractor")
builder.add_conditional_edges("entity_extractor", route_extraction, {
    "linkedin_fallback": "linkedin_fallback",
    "enrichment_tool": "enrichment_tool"
})
builder.add_edge("linkedin_fallback", "entity_extractor")

builder.add_edge("enrichment_tool", "save_to_db")
builder.add_edge("save_to_db", "human_approval_node")
builder.add_edge("human_approval_node", "process_next")

# Persistent checkpointer
conn = sqlite3.connect("checkpoints.sqlite", check_same_thread=False)
memory = SqliteSaver(conn)

graph = builder.compile(
    checkpointer=memory,
    interrupt_before=["human_approval_node"]
)
