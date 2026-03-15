"""
EmergencyProfile ORM model
"""
import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, ForeignKey, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from app.core.database import Base


class EmergencyProfile(Base):
    __tablename__ = "emergency_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    blood_group: Mapped[str | None] = mapped_column(String(10), nullable=True)
    allergies: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    current_medications: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    emergency_contacts: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship(  # noqa: F821
        "User", back_populates="emergency_profile"
    )

    def __repr__(self) -> str:
        return f"<EmergencyProfile id={self.id} user_id={self.user_id}>"
