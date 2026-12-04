from typing import TypedDict
class AgentState(TypedDict, total=False): message: str; route: str; result: dict; iterations: int
