import uuid
from sqlalchemy import (
    Column,
    String,
    Integer,
    ForeignKey,
    Boolean,
    DateTime,
    Text,
    Float,
    func,
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
from connections.database_creation import Base


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    chat_session_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_sessions.id", ondelete="CASCADE")
    )
    message = Column(Text)
    role = Column(String)
    needs_human_review = Column(Boolean)
    datetime = Column(DateTime, nullable=False, server_default=func.now())
    image_path = Column(String, nullable=True, default="None")
    chat_session = relationship(
        "ChatSession", back_populates="messages", passive_deletes=True
    )
    is_deleted = Column(Boolean, nullable=False, default=False)
