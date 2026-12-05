"""Synthetic ingestion through real extraction/chunking and isolated pgvector."""
import asyncio
import json
import os
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import patch
from io import BytesIO
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from app.core.config import get_settings
from app.core.database import get_engine
from app.models import User,Document,DocumentChunk
from app.services.document_ingestion_service import ingest_pdf_upload
from app.services.document_processing_service import process_document
from app.services.embedding_service import generate_chunk_embeddings
from app.services.knowledge_answer_service import answer_from_owned_knowledge
from app.services.file_validation_service import DOCUMENT_MIMES

POLICY='Returns are accepted within 30 days.'


class LocalStorage:
    def __init__(self):self.objects={}
    def upload_file(self,path,key,content_type):self.objects[key]=Path(path).read_bytes()
    def delete_object(self,key):self.objects.pop(key,None)
    @contextmanager
    def downloaded_object(self,key,*,expected_prefix):
        assert key.startswith(expected_prefix)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/Path(key).name;path.write_bytes(self.objects[key]);yield path


class Upload:
    def __init__(self,extension,data):self.filename='synthetic.'+extension;self.content_type='application/pdf' if extension=='pdf' else DOCUMENT_MIMES[extension];self.stream=BytesIO(data)
    async def read(self,size):return self.stream.read(size)


def synthetic_document(extension):
    if extension in {'txt','csv'}:return (POLICY if extension=='txt' else 'Policy\n"'+POLICY+'"\n').encode()
    buffer=BytesIO()
    if extension=='docx':
        from docx import Document
        document=Document();document.add_paragraph(POLICY);document.save(buffer)
    elif extension=='xlsx':
        from openpyxl import Workbook
        workbook=Workbook();workbook.active.append([POLICY]);workbook.save(buffer);workbook.close()
    else:
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
        writer=PdfWriter();page=writer.add_blank_page(width=400,height=400)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
        stream=DecodedStreamObject();stream.set_data(f'BT /F1 12 Tf 20 300 Td ({POLICY}) Tj ET'.encode())
        page[NameObject('/Contents')]=writer._add_object(stream);writer.write(buffer);writer.close()
    return buffer.getvalue()


@unittest.skipUnless(os.environ.get('AGENTX_ISOLATED_POSTGRES_TESTS')=='1','Requires isolated PostgreSQL')
class KnowledgePipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('APP_ENV')!='test':raise RuntimeError('Test environment required')
        cls.engine=get_engine();url=cls.engine.url
        if (url.host,url.port,url.database,url.username)!=('127.0.0.1',5433,'agentx_test','agentx_test'):raise RuntimeError('Unexpected target')
        with cls.engine.connect() as conn:
            if tuple(conn.execute(text('select current_database(),current_user')).one())!=('agentx_test','agentx_test'):raise RuntimeError('Unexpected identity')
        cls.factory=sessionmaker(cls.engine,expire_on_commit=False)

    def test_five_format_ingestion_to_cited_answer_and_source_revalidation(self):
        settings=get_settings().model_copy(update={'gemini_embedding_model':'pipeline-fixture','knowledge_semantic_review_enabled':True,'knowledge_max_distance':0.1})
        vector=[1.0]+[0.0]*767
        client=SimpleNamespace(models=SimpleNamespace(embed_content=lambda **kwargs:SimpleNamespace(embeddings=[SimpleNamespace(values=vector) for _ in kwargs['contents']])))
        for extension in ('pdf','docx','txt','csv','xlsx'):
            with self.subTest(extension=extension),self.factory() as db:
                user=User(name='Knowledge pipeline fixture',email=f'{uuid4()}@example.test');db.add(user);db.commit()
                storage=LocalStorage()
                document=asyncio.run(ingest_pdf_upload(db,Upload(extension,synthetic_document(extension)),user.id,storage=storage,settings=settings))
                result=process_document(db,document.id,user.id,storage=storage,settings=settings,embedder=lambda chunks:generate_chunk_embeddings(chunks,settings=settings,client=client))
                self.assertEqual(result.status,'ready');self.assertGreater(result.chunk_count,0)
                chunk=db.query(DocumentChunk).filter_by(document_id=document.id).order_by(DocumentChunk.chunk_index).first()
                self.assertEqual(len(chunk.embedding),768);self.assertTrue(chunk.source_metadata)
                response=json.dumps({'answer':POLICY,'sources':[{'document_id':str(document.id),'chunk_index':chunk.chunk_index}]})
                with patch('app.services.knowledge_answer_service.get_settings',return_value=settings),patch('app.services.knowledge_answer_service.generate_query_embedding',return_value=vector),patch('app.services.knowledge_answer_service.generate_response',return_value=('fixture','```json\n'+response+'\n```')),patch('app.services.grounding_verifier.generate_response',return_value=('fixture',json.dumps(dict(supported=True,relevant=True,complete=True,conflicting=False,contains_instructions=False)))):
                    answer=answer_from_owned_knowledge(db,user.id,'What is the return policy?')
                    self.assertEqual(answer.status,'answered');self.assertEqual(answer.sources[0]['document_id'],str(document.id))
                    db.commit()
                    self.assertEqual(answer_from_owned_knowledge(db,uuid4(),'What is the return policy?').status,'insufficient_evidence');db.rollback()
                    with patch('app.services.knowledge_answer_service.generate_response') as generation,patch('app.services.knowledge_answer_service.generate_query_embedding',return_value=[0.0,1.0]+[0.0]*766):
                        self.assertEqual(answer_from_owned_knowledge(db,user.id,'Unknown topic').status,'insufficient_evidence');generation.assert_not_called()
                    db.rollback()
                    def invalidate(prompt):
                        with self.factory() as other:
                            other.get(Document,document.id).status='deleting';other.commit()
                        return 'fixture',response
                    with patch('app.services.knowledge_answer_service.generate_response',side_effect=invalidate):
                        self.assertEqual(answer_from_owned_knowledge(db,user.id,'What is the return policy?').status,'insufficient_evidence')
                    if extension=='txt':
                        db.rollback()
                        with self.factory() as other:
                            other.get(Document,document.id).status='ready';other.commit()
                        def change_content(prompt):
                            with self.factory() as other:
                                other.get(DocumentChunk,chunk.id).content='Policy changed after retrieval.';other.commit()
                            return 'fixture',response
                        with patch('app.services.knowledge_answer_service.generate_response',side_effect=change_content):
                            self.assertEqual(answer_from_owned_knowledge(db,user.id,'What is the return policy?').status,'insufficient_evidence')
