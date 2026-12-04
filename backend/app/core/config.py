from functools import lru_cache
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def parse_cors_origins(value: object) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, list):
        return value
    return []


class ProviderReadGrant(BaseModel):
    """Server-provisioned permission for one owner, credential and provider record."""
    model_config = ConfigDict(extra="forbid", frozen=True)
    owner_id: UUID
    provider: Literal["hubspot", "resend"]
    record_id: str = Field(min_length=1, max_length=64)
    credential_sha256: str = Field(pattern="^[0-9a-f]{64}$")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AgentX API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: Annotated[list[str], NoDecode, BeforeValidator(parse_cors_origins)] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )
    database_url: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    gemini_timeout_ms: int = Field(default=30000, ge=1000, le=120000)
    gemini_generation_max_retries: int = Field(default=2, ge=0, le=2)
    gemini_embedding_model: str = "gemini-embedding-2"
    gemini_embedding_dimensions: int = Field(default=768, ge=1, le=3072)
    embedding_batch_size: int = Field(default=10, ge=1, le=100)
    embedding_max_retries: int = Field(default=2, ge=0, le=5)
    redis_url: str = "redis://localhost:6379/0"
    tavily_api_key: str | None = None
    tavily_research_enabled: bool = False
    tavily_user_search_enabled: bool = False
    resend_api_key: str | None = None
    resend_status_enabled: bool = False
    hubspot_lookup_enabled: bool = False
    provider_read_grants: list[ProviderReadGrant] = Field(default_factory=list)
    agent_max_iterations: int = Field(default=10, ge=1, le=50)
    agent_require_approval: bool = True
    document_max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    document_max_download_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    document_upload_chunk_bytes: int = Field(default=64 * 1024, ge=1024, le=1024 * 1024)
    document_chunk_size_chars: int = Field(default=2000, ge=1, le=1_000_000)
    document_chunk_overlap_chars: int = Field(default=200, ge=0, le=999_999)
    document_processing_lease_seconds: int = Field(default=900, ge=30, le=86400)
    document_processing_max_attempts: int = Field(default=3, ge=1, le=20)
    document_processing_retry_backoff_seconds: int = Field(default=30, ge=0, le=3600)
    document_deletion_enabled: bool = False
    knowledge_chat_enabled: bool = False
    knowledge_semantic_review_enabled: bool = False
    knowledge_top_k: int = Field(default=5, ge=1, le=50)
    knowledge_max_distance: float = Field(default=0.4, ge=0, le=2, allow_inf_nan=False)
    sandbox_workflows_enabled: bool = False
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_storage_bucket: str | None = None
    supabase_service_role_key: str | None = None

    @model_validator(mode="after")
    def validate_document_chunk_settings(self) -> "Settings":
        if self.knowledge_chat_enabled and not self.knowledge_semantic_review_enabled:
            raise ValueError('Knowledge chat requires semantic review to be enabled.')
        if self.document_chunk_overlap_chars >= self.document_chunk_size_chars:
            raise ValueError("DOCUMENT_CHUNK_OVERLAP_CHARS must be smaller than DOCUMENT_CHUNK_SIZE_CHARS.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
