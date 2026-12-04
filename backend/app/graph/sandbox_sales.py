"""Bounded deterministic sandbox planning graph; no external providers."""
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from app.agents.sandbox_planning import CRM_ONLY_STEPS


class SalesState(TypedDict, total=False):
    objective: str
    company: str
    research: dict
    qualification: dict
    plan: list
    planning: dict
    planning_proposal: dict
    approval_resumed: bool


def supervisor(state: SalesState):
    proposal=state.get("planning_proposal")
    return {"planning": proposal if proposal is not None else {"mode":"deterministic", "objective":state["objective"], "steps":["research","qualify","create_crm_lead"]}}


def research(state: SalesState):
    return {"research": {"mode": "fixture", "company": state["company"], "evidence": [], "message": "No verified company research was performed."}}


def qualify(state: SalesState):
    return {"qualification": {"score": None, "status": "insufficient_evidence", "criteria": {"fit": "unknown", "need": "unknown", "budget": "unknown"}}}


def prepare(state: SalesState):
    if next_sales_step(state) == "prepare":
        return {"plan": [
            {"id": "plan", "worker": "supervisor", "status": "completed",
             "mode": "gemini", "result": state["planning"]},
            {"id": "create_crm_lead", "worker": "crm", "status": "awaiting_approval",
             "depends_on": [], "mode": "SANDBOX", "risk": "business_mutation"},
        ]}
    return {"plan": [
        {"id":"plan", "worker":"supervisor", "status":"completed", "mode":state["planning"]["mode"], "result":state["planning"]},
        {"id":"research", "worker":"research", "status":"completed", "mode":"fixture", "result":state["research"]},
        {"id":"qualify", "worker":"sales", "status":"completed", "depends_on":["research"], "result":state["qualification"]},
        {"id":"create_crm_lead", "worker":"crm", "status":"awaiting_approval", "depends_on":["qualify"], "mode":"SANDBOX", "risk":"business_mutation"},
    ]}


def wait_for_approval(state: SalesState):
    decision = interrupt({"kind":"sandbox_approval_required"})
    if decision != "approved":
        raise ValueError("A verified approval is required")
    return {"approval_resumed": True}


def prepare_email(state: SalesState):
    return {"plan":[{"id":"prepare_email","worker":"sales","status":"completed","mode":"deterministic"},
                    {"id":"send_sandbox_email","worker":"communications","status":"awaiting_approval","depends_on":["prepare_email"],"mode":"SANDBOX","risk":"business_mutation"}]}


def build_email_graph(checkpointer=None):
    graph=StateGraph(SalesState)
    graph.add_node("prepare_email",prepare_email); graph.add_node("approval",wait_for_approval)
    graph.add_edge(START,"prepare_email"); graph.add_edge("prepare_email","approval"); graph.add_edge("approval",END)
    return graph.compile(checkpointer=checkpointer)


def prepare_support(state: SalesState):
    return {"plan":[{"id":"review_ticket","worker":"support","status":"completed","mode":"deterministic","result":{"knowledge":"not_used","outcome":"human_review_required"}},
                    {"id":"escalate_ticket","worker":"support","status":"awaiting_approval","depends_on":["review_ticket"],"mode":"SANDBOX","risk":"business_mutation"}]}


def build_support_graph(checkpointer=None):
    graph=StateGraph(SalesState)
    graph.add_node("prepare_support",prepare_support); graph.add_node("approval",wait_for_approval)
    graph.add_edge(START,"prepare_support"); graph.add_edge("prepare_support","approval"); graph.add_edge("approval",END)
    return graph.compile(checkpointer=checkpointer)


def prepare_support_resolution(state: SalesState):
    return {"plan":[{"id":"prepare_resolution","worker":"support","status":"completed","mode":"human_provided","result":{"knowledge":"not_used"}},
                    {"id":"resolve_ticket","worker":"support","status":"awaiting_approval","depends_on":["prepare_resolution"],"mode":"SANDBOX","risk":"business_mutation"}]}


def build_support_resolution_graph(checkpointer=None):
    graph=StateGraph(SalesState)
    graph.add_node("prepare_resolution",prepare_support_resolution); graph.add_node("approval",wait_for_approval)
    graph.add_edge(START,"prepare_resolution"); graph.add_edge("prepare_resolution","approval"); graph.add_edge("approval",END)
    return graph.compile(checkpointer=checkpointer)


def prepare_lead_update(state: SalesState):
    return {"plan":[{"id":"prepare_update","worker":"crm","status":"completed","mode":"deterministic"},
                    {"id":"update_crm_lead","worker":"crm","status":"awaiting_approval","depends_on":["prepare_update"],"mode":"SANDBOX","risk":"business_mutation"}]}


def build_lead_update_graph(checkpointer=None):
    graph=StateGraph(SalesState)
    graph.add_node("prepare_update",prepare_lead_update); graph.add_node("approval",wait_for_approval)
    graph.add_edge(START,"prepare_update"); graph.add_edge("prepare_update","approval"); graph.add_edge("approval",END)
    return graph.compile(checkpointer=checkpointer)


def next_sales_step(state: SalesState):
    planning = state["planning"]
    if planning.get("mode") == "gemini" and planning.get("steps") == CRM_ONLY_STEPS:
        return "prepare"
    return "research"


def build_graph(checkpointer=None):
    graph = StateGraph(SalesState)
    graph.add_node("supervisor", supervisor); graph.add_node("research", research); graph.add_node("qualify", qualify); graph.add_node("prepare", prepare); graph.add_node("approval",wait_for_approval)
    graph.add_edge(START,"supervisor")
    graph.add_conditional_edges("supervisor", next_sales_step, {"prepare":"prepare", "research":"research"})
    graph.add_edge("research","qualify"); graph.add_edge("qualify","prepare"); graph.add_edge("prepare","approval"); graph.add_edge("approval",END)
    return graph.compile(checkpointer=checkpointer)


