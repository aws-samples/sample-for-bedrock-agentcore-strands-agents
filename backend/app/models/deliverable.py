from sqlalchemy import Column, String, DateTime, Enum, ForeignKey, BigInteger, func
from sqlalchemy.orm import relationship
import enum
from app.core.database import Base


class DeliverableType(str, enum.Enum):
    IMAGE = "image"
    VIDEO = "video"
    DOCUMENT = "document"
    WEBPAGE = "webpage"


class Deliverable(Base):
    __tablename__ = "deliverables"

    id = Column(String(36), primary_key=True)  # UUID
    user_id = Column(
        String(255),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    conversation_id = Column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    name = Column(String(500), nullable=False)
    type = Column(Enum(DeliverableType, values_callable=lambda x: [e.value for e in x]), nullable=False)
    s3_key = Column(String(1000), nullable=False)
    size = Column(BigInteger, nullable=False)  # File size in bytes
    content_type = Column(String(255), nullable=False)  # MIME type
    created_at = Column(DateTime, server_default=func.now(), index=True)

    # Relationships
    user = relationship("User", back_populates="deliverables")
    conversation = relationship("Conversation", back_populates="deliverables")

    def __repr__(self):
        return f"<Deliverable(id={self.id}, name={self.name})>"
