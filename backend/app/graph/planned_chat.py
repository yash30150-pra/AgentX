"""Execute a validated chat plan using the local, read-only specialist tools."""
from langgraph.graph import END, START, StateGraph
from typing import TypedDict

from app.agents.planning import propose_plan
from app.services.agent_service import by_type
from app.tools.registry import get_tool
from app.services.task_progress_service import persist_progress
from app.graph.evidence import evidence_inputs


class Progress(TypedDict):
    results: dict


def run_chat_plan(db, task, objective, max_steps, history=None):
    tracking = {"execution_tracking": task.result["execution_tracking"]} if task.result and "execution_tracking" in task.result else {}
    proposal = propose_plan(objective, max_steps=min(10, max_steps), history=history)
    plan = proposal.plan
    summary = {"source": proposal.source, "steps": [step.model_dump() for step in plan.steps]}
    if proposal.failure_code:summary['failure_code']=proposal.failure_code
    persist_progress(db,task,{**tracking,"planning": summary, "tools": [], "execution_status": "validating"})
    if proposal.source == "fallback":
        notices={
            'provider_configuration':'Gemini planning is not configured.',
            'provider_upstream':'Gemini planning failed at the provider. Check model availability and safe server diagnostics.',
        }
        return summary, [], notices.get(proposal.failure_code,'AgentX rejected the execution plan. Diagnostic category: '+(proposal.failure_code or 'unavailable'))
    if plan.missing_information:
        return summary, [], "More information is required. " + " ".join(plan.missing_information)

    # Resolve the entire plan before performing even the first lookup.
    workers = {}
    for step in plan.steps:
        if not step.tool:
            continue
        if step.tool == "search_knowledge_base":
            return summary, [], "Document retrieval requires the separate knowledge workflow."
        if step.tool in {'list_sandbox_leads','list_open_support_tickets'}:
            from app.models import Conversation
            conversation=db.get(Conversation,task.conversation_id)
            tool=get_tool(step.tool,db=db,owner=conversation.user_id if conversation else None)
        else:
            tool = get_tool(step.tool)
        agent = by_type(db, step.agent)
        if tool is None or tool.requires_approval or agent is None or agent.status != "active":
            return summary, [], "The plan requires a capability unavailable in this chat."
        workers[step.step_id] = (tool, agent.id)

    persist_progress(db,task,{**tracking,"planning":summary,"tools":[],"execution_status":"running"})

    def advance(state):
        results = dict(state["results"])
        step = plan.steps[len(results)]
        persist_progress(db,task,{**tracking,"planning":summary,"tools":list(results.values()),"execution_status":"running","active_step":step.step_id})
        result = {"step_id": step.step_id, "agent": step.agent, "tool_name": step.tool,'depends_on':step.depends_on}
        evidence,skip_reason=evidence_inputs(step,results)
        if skip_reason:
            result.update(status='skipped',skip_reason=skip_reason,output={})
        elif step.step_id in workers:
            tool, agent_id = workers[step.step_id]
            inputs = {key: results[key]["output"] for key in step.depends_on}
            output = tool.execute(db, agent_id, task.id, {"message": objective, "topic": objective, "dependencies": inputs,**evidence})
            result.update(output=output, status="failed" if output.get("status") == "error" else "completed")
        else:
            result.update(output={}, status="review_only")
        results[step.step_id] = result
        persist_progress(db,task,{**tracking,"planning":summary,"tools":list(results.values()),"execution_status":"failed" if any(row['status']=='failed' for row in results.values()) else 'running'})
        return {"results": results}

    def next_step(state):
        results = state["results"]
        if len(results) == len(plan.steps):
            return END
        return "specialist"

    graph = StateGraph(Progress)
    graph.add_node("specialist", advance)
    graph.add_edge(START, "specialist")
    graph.add_conditional_edges("specialist", next_step, ["specialist", END])
    state = graph.compile().invoke({"results": {}}, {"recursion_limit": len(plan.steps) + 2})
    return summary, list(state["results"].values()), None
