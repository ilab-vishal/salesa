from sqlalchemy import (
    Column,
    Boolean,
    DateTime,
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
from datetime import datetime
import uuid
from connections.database_creation import Base


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    datetime = Column(DateTime, nullable=False, default=datetime.utcnow)
    messages = relationship(
        "ChatMessage", back_populates="chat_session", passive_deletes=True
    )
    is_deleted = Column(Boolean, nullable=False, default=False)