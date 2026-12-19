from typing import TypedDict

from langgraph.graph import END, START, StateGraph

import database
from planner import Action, plan


class State(TypedDict, total=False):
    message: str
    action: Action
    result: dict


def interpret(state):
    return {"action": plan(state["message"])}


def run_tool(state):
    return {"result": database.execute(state["message"], state["action"])}


graph = StateGraph(State)
graph.add_node("interpret", interpret)
graph.add_node("run_tool", run_tool)
graph.add_edge(START, "interpret")
graph.add_edge("interpret", "run_tool")
graph.add_edge("run_tool", END)
workflow = graph.compile()
