from langgraph.graph import END, START, StateGraph
from app.agents.state import AgentState
from app.agents.supervisor import route_intent
from app.agents.sales_agent import respond as sales
from app.agents.support_agent import respond as support
def supervisor(state: AgentState): return {"route":route_intent(state["message"]),"iterations":state.get("iterations",0)+1}
def sales_node(state: AgentState): return {"result":sales(state["message"])}
def support_node(state: AgentState): return {"result":support(state["message"])}
def general_node(state: AgentState): return {"result":{"response":"Supervisor Agent received your request and will coordinate a specialist when needed.","tools":[]}}
def choose(state): return state["route"]
def build_workflow():
 graph=StateGraph(AgentState); graph.add_node("supervisor",supervisor); graph.add_node("sales",sales_node); graph.add_node("support",support_node); graph.add_node("general",general_node); graph.add_edge(START,"supervisor"); graph.add_conditional_edges("supervisor",choose,{"sales":"sales","support":"support","supervisor":"general"}); graph.add_edge("sales",END); graph.add_edge("support",END); graph.add_edge("general",END); return graph.compile()
workflow=build_workflow()
