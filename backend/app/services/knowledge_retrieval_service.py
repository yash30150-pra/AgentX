"""Owner-scoped vector search; intentionally not registered as an API/tool."""
from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real
from typing import Any, Sequence
from uuid import UUID

from sqlalchemy import text,and_,or_
from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk


@dataclass(frozen=True)
class RetrievedChunk:
    document_id: UUID
    document_name: str
    chunk_index: int
    content: str
    source_metadata: dict[str, Any]
    distance: float


def search_owned_chunks(
    db: Session, user_id: UUID, query_vector: Sequence[float], *, embedding_model: str,
    dimensions: int = 768, top_k: int = 5, max_distance: float = 0.4,
) -> list[RetrievedChunk]:
    """Search ready documents of one trusted owner in a compatible vector space."""
    if not isinstance(user_id, UUID) or not embedding_model or dimensions != 768:
        raise ValueError("A valid owner and compatible embedding configuration are required")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 50:
        raise ValueError("top_k must be between 1 and 50")
    if isinstance(max_distance, bool) or not isinstance(max_distance, Real) or not math.isfinite(max_distance) or not 0 <= max_distance <= 2:
        raise ValueError("max_distance must be between 0 and 2")
    if len(query_vector) != dimensions or any(isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) for value in query_vector):
        raise ValueError("The query embedding is invalid")
    if not any(query_vector):
        raise ValueError("A zero vector cannot be used for cosine search")
    # Supabase installs the vector operators in extensions; local test DBs may
    # install them in public. SET LOCAL cannot outlive this transaction.
    db.execute(text("SET LOCAL search_path TO public, extensions"))
    distance = DocumentChunk.embedding.cosine_distance(list(query_vector))
    rows = (db.query(DocumentChunk, Document.original_filename, distance.label("distance"))
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(Document.user_id == user_id, Document.status == "ready",
                    DocumentChunk.embedding_model == embedding_model,
                    DocumentChunk.embedding_dimensions == dimensions, distance <= max_distance)
            .order_by(distance, DocumentChunk.id)
            .limit(top_k).all())
    return [RetrievedChunk(document_id=chunk.document_id, document_name=filename,
                           chunk_index=chunk.chunk_index, content=chunk.content,
                           source_metadata=chunk.source_metadata, distance=float(score))
            for chunk, filename, score in rows]


def sources_still_authorized(db,user_id,sources,retrieved):
    """Recheck current access/content after provider work and hold read locks to commit."""
    expected={(str(row.document_id),row.chunk_index):row.content for row in retrieved}
    selected=[and_(DocumentChunk.document_id==UUID(source['document_id']),DocumentChunk.chunk_index==source['chunk_index']) for source in sources]
    rows=(db.query(DocumentChunk.document_id,DocumentChunk.chunk_index,DocumentChunk.content)
          .join(Document,Document.id==DocumentChunk.document_id)
          .filter(Document.user_id==user_id,Document.status=='ready',or_(*selected))
          .with_for_update(read=True,of=(Document,DocumentChunk)).all())
    current={(str(document_id),index):content for document_id,index,content in rows}
    return all(current.get((source['document_id'],source['chunk_index']))==expected.get((source['document_id'],source['chunk_index']))
               and (source['document_id'],source['chunk_index']) in current for source in sources)
