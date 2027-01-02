from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Text,
    Index,
    Boolean,
    ForeignKey,
)
from sqlalchemy.orm import relationship

from app.core.db import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    file_name = Column(String(500), nullable=False)
    mime_type = Column(String(100), nullable=True)
    version = Column(String(50), default="1.0", nullable=False)
    status = Column(String(50), default="uploaded", nullable=False)  # uploaded, processing, completed, failed, inactive
    is_active = Column(Boolean, default=True, nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    error_summary = Column(Text, nullable=True)
    uploaded_at = Column(DateTime, nullable=False, default=_utc_now)
    processed_at = Column(DateTime, nullable=True)

    # Relationships
    uploader = relationship("User", back_populates="uploaded_documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_documents_uploaded_by", "uploaded_by"),
        Index("ix_documents_status_active", "status", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<Document id={self.id} title={self.title} status={self.status}>"

    @property
    def is_completed(self) -> bool:
        return self.status == "completed" and self.is_active

    @property
    def is_processing(self) -> bool:
        return self.status == "processing"


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index = Column(Integer, nullable=False)
    page_number = Column(Integer, nullable=True)
    section = Column(String(200), nullable=True)
    text = Column(Text, nullable=False)
    token_count = Column(Integer, nullable=True)
    metadata_json = Column(Text, nullable=True)
    embedding_id = Column(String(255), nullable=True)  # reference to ChromaDB vector ID
    created_at = Column(DateTime, nullable=False, default=_utc_now)

    # Relationships
    document = relationship("Document", back_populates="chunks")

    __table_args__ = (
        Index("ix_chunks_document_id", "document_id"),
        Index("ix_chunks_document_chunk", "document_id", "chunk_index"),
    )

    def __repr__(self) -> str:
        return f"<DocumentChunk id={self.id} document_id={self.document_id} chunk_index={self.chunk_index}>"