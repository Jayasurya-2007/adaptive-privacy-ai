from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from app.database.session import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), default="user", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    documents = relationship("Document", back_populates="owner", cascade="all, delete-orphan")
    privacy_policies = relationship("PrivacyPolicy", back_populates="user", cascade="all, delete-orphan")
    chat_histories = relationship("ChatHistory", back_populates="user", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="user", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(128), nullable=False)
    file_size = Column(Integer, nullable=False)
    encrypted_file_path = Column(String(512), nullable=True)
    encryption_status = Column(String(32), default="pending", nullable=False)
    sensitivity_score = Column(Integer, default=0, nullable=False)
    privacy_level = Column(String(32), default="low", nullable=False)
    processing_status = Column(String(32), default="pending", nullable=False)
    page_count = Column(Integer, default=1, nullable=False)
    chunk_count = Column(Integer, default=0, nullable=False)
    masked_text_preview = Column(Text, nullable=True)
    uploaded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    owner = relationship("User", back_populates="documents")
    sensitive_entities = relationship(
        "SensitiveEntity", back_populates="document", cascade="all, delete-orphan"
    )
    privacy_policies = relationship(
        "PrivacyPolicy", back_populates="document", cascade="all, delete-orphan"
    )
    chat_histories = relationship("ChatHistory", back_populates="document")


class SensitiveEntity(Base):
    __tablename__ = "sensitive_entities"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_type = Column(String(64), nullable=False, index=True)
    confidence_score = Column(Float, nullable=False)
    # Only masked/tokenized placeholder (e.g. [EMAIL], [BANK_ACCOUNT_1]); never raw PII.
    masked_value = Column(String(128), nullable=False)
    weight = Column(Integer, default=0, nullable=False)
    page_number = Column(Integer, default=1, nullable=False)

    document = relationship("Document", back_populates="sensitive_entities")


class PrivacyPolicy(Base):
    __tablename__ = "privacy_policies"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=True, index=True
    )
    privacy_level = Column(String(32), default="medium", nullable=False)
    masking_enabled = Column(Boolean, default=True, nullable=False)
    reversible_tokenization = Column(Boolean, default=False, nullable=False)
    local_ai_only = Column(Boolean, default=True, nullable=False)
    weights_json = Column(Text, nullable=True)
    masked_categories_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="privacy_policies")
    document = relationship("Document", back_populates="privacy_policies")


class ChatHistory(Base):
    __tablename__ = "chat_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(
        Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    sources_json = Column(Text, nullable=True)
    privacy_mode = Column(String(32), default="medium", nullable=False)
    latency_ms = Column(Float, default=0.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="chat_histories")
    document = relationship("Document", back_populates="chat_histories")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(64), nullable=False, index=True)
    document_id = Column(Integer, nullable=True, index=True)
    timestamp = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    status = Column(String(32), nullable=False)
    # Structured non-PII operational summary
    details = Column(Text, nullable=True)

    user = relationship("User", back_populates="audit_logs")
