"""Serialize requests by owner and explicit client-generated UUID."""
import hashlib
import json
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.models import SandboxWorkflow


def prepare(db: Session, owner: UUID, key: UUID | None, action: str, payload: dict):
    if key is None:
        return None, None
    encoded = json.dumps({'action': action, 'payload': payload}, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
    digest = hashlib.sha256(encoded).hexdigest()
    lock = int.from_bytes(hashlib.sha256(f'{owner}:{key}'.encode()).digest()[:8], 'big', signed=True)
    db.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key': lock})
    existing = db.query(SandboxWorkflow).filter_by(user_id=owner, idempotency_key=key).one_or_none()
    if existing is not None and existing.request_hash != digest:
        raise HTTPException(409, 'Idempotency key was already used for a different request.')
    return existing, digest
