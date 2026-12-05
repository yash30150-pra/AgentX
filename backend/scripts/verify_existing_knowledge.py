"""Read-only, provider-backed acceptance using an existing isolated synthetic source.

Never uploads/reprocesses documents or creates a task. Only sanitized verification
booleans and source IDs are saved; no credentials, source text or provider body.
"""
import json
import logging
import re
from pathlib import Path
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import get_engine
from app.models import Task, Conversation, Document, DocumentChunk
from app.services.knowledge_answer_service import answer_from_owned_knowledge


def main():
    settings=get_settings();engine=get_engine()
    if engine is None:raise RuntimeError('Isolated database configuration required')
    url=engine.url
    if settings.app_env!='test' or (url.host,url.port,url.database,url.username)!=('127.0.0.1',5433,'agentx_test','agentx_test'):
        raise RuntimeError('Unexpected test target')
    if not settings.knowledge_semantic_review_enabled:raise RuntimeError('Semantic review required')
    logging.getLogger('httpx').setLevel(logging.WARNING)
    report={'scope':'Existing synthetic document; isolated PostgreSQL read-only operations; genuine Gemini query embedding, generation and semantic review. No upload, processing, Storage call or browser claim.',
            'task_id':'515ca219-ce87-4dc0-895a-cf808c4b44d7','generation_model':settings.gemini_model,
            'semantic_review_enabled':True}
    with Session(engine) as db:
        if tuple(db.execute(text('select current_database(),current_user')).one())!=('agentx_test','agentx_test'):
            raise RuntimeError('Unexpected connected identity')
        task=db.get(Task,UUID(report['task_id']))
        if task is None:raise RuntimeError('Existing test task missing')
        owner=db.get(Conversation,task.conversation_id).user_id
        document=db.get(Document,UUID('267cdb2c-a369-41f0-9d65-c4e8bb5c7db6'))
        if document is None or document.user_id!=owner or document.status!='ready' or document.original_filename!='AgentX-Knowledge-Test.txt':
            raise RuntimeError('Expected owned ready synthetic source missing')
        report.update(document_id=str(document.id),document_status=document.status,
                      existing_chunk_count=db.query(DocumentChunk).filter_by(document_id=document.id).count())
        try:
            result=answer_from_owned_knowledge(db,owner,task.description)
            checks={label:bool(re.search(pattern,result.answer or '',re.I)) for label,pattern in {
                'enterprise_discount':r'20\s*%', 'free_trial':r'14[\s-]+days?',
                'critical_response':r'2[\s-]+hours?', 'escalation_deadline':r'6[\s-]+hours?',
                'refund_period':r'15[\s-]+days?'}.items()}
            report.update(answer_status=result.status,diagnostics=result.diagnostics,fact_checks=checks,
                          source_count=len(result.sources),source_document_matches=bool(result.sources) and all(s['document_id']==str(document.id) for s in result.sources))
            report['status']='passed' if result.status=='answered' and all(checks.values()) and report['source_document_matches'] else 'failed_or_abstained'
        except Exception as exc:
            report.update(status='blocked_or_failed',error_type=type(exc).__name__,stage=getattr(exc,'stage',None),reason=getattr(exc,'code',None))
        finally:db.rollback()
    destination=Path(__file__).resolve().parents[2]/'deliverables'/'RAG_MULTIPART_VERIFICATION.json'
    destination.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report))


if __name__=='__main__':main()
