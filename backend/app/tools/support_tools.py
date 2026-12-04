from app.tools.base import Tool
from app.services.knowledge_answer_service import answer_from_owned_knowledge


class OwnedKnowledgeSearch(Tool):
 name="search_knowledge_base"; description="Search the authenticated user's processed documents"
 def __init__(self, db, user_id): self.db=db; self.user_id=user_id
 def run(self,p):
  result=answer_from_owned_knowledge(self.db,self.user_id,p["message"])
  return {"status":result.status,"answer":result.answer,"sources":result.sources}

class ClassifySupportTicket(Tool):
 name="classify_support_ticket"; description="Classify support issue"
 def run(self,p):
  text=p.get("message","").lower(); urgency="urgent" if any(x in text for x in ["refund","fraud","security","angry","outage"]) else "normal"; return {"category":"general", "urgency":urgency}
