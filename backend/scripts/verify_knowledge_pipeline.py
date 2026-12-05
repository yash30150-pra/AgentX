"""Provider-backed synthetic RAG exercise, isolated DB and fixture storage only."""
import asyncio
import json
from pathlib import Path
from uuid import uuid4
from sqlalchemy import text
from sqlalchemy.orm import Session
from google import genai
from google.genai import types
from app.core.config import get_settings
from app.core.database import get_engine
from app.models import User,DocumentChunk
from app.services.document_ingestion_service import ingest_pdf_upload
from app.services.document_processing_service import process_document
from app.services.embedding_service import generate_chunk_embeddings
from app.services.knowledge_answer_service import answer_from_owned_knowledge
from tests.test_knowledge_pipeline import LocalStorage,Upload,synthetic_document


def main():
    settings=get_settings();engine=get_engine();url=engine.url
    if settings.app_env!='test' or (url.host,url.port,url.database,url.username)!=('127.0.0.1',5433,'agentx_test','agentx_test'):raise RuntimeError('Unexpected test target')
    with engine.connect() as conn:
        if tuple(conn.execute(text('select current_database(),current_user')).one())!=('agentx_test','agentx_test'):raise RuntimeError('Unexpected connected identity')
    report={'scope':'Synthetic TXT ingestion to grounded answer; isolated PostgreSQL, local fixture storage, genuine Gemini embedding/generation/review. No browser or Supabase Storage claim.',
            'generation_model':settings.gemini_model,'embedding_model':settings.gemini_embedding_model,'semantic_review_enabled':settings.knowledge_semantic_review_enabled}
    stage='ingestion'
    try:
        if not settings.knowledge_semantic_review_enabled:raise RuntimeError('Semantic review is required')
        with Session(engine,expire_on_commit=False) as db:
            user=User(name='Live synthetic knowledge fixture',email=f'{uuid4()}@example.test');db.add(user);db.commit()
            storage=LocalStorage();document=asyncio.run(ingest_pdf_upload(db,Upload('txt',synthetic_document('txt')),user.id,storage=storage,settings=settings))
            report['document_id']=str(document.id)
            stage='processing_and_embeddings'
            client=genai.Client(api_key=settings.gemini_api_key,http_options=types.HttpOptions(timeout=settings.gemini_timeout_ms))
            try:result=process_document(db,document.id,user.id,storage=storage,settings=settings,embedder=lambda chunks:generate_chunk_embeddings(chunks,settings=settings,client=client))
            finally:client.close()
            report.update(processing_status=result.status,chunk_count=result.chunk_count,dimensions=result.embedding_dimensions)
            stage='retrieval_generation_and_verification'
            answer=answer_from_owned_knowledge(db,user.id,'What is the return policy?')
            db.commit()
            report.update(answer_status=answer.status,source_count=len(answer.sources),source_document_matches=bool(answer.sources) and all(source['document_id']==str(document.id) for source in answer.sources))
            report['status']='passed' if answer.status=='answered' and report['source_document_matches'] else 'abstained'
    except Exception as exc:
        report.update(status='blocked_or_failed',stage=stage,error_type=type(exc).__name__,error_code=getattr(exc,'code',None))
    path=Path(__file__).resolve().parents[2]/'deliverables'/'KNOWLEDGE_PIPELINE_VERIFICATION.json'
    path.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))


if __name__=='__main__':main()
