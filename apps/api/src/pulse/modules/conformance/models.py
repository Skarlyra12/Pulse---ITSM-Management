"""Persistence for conformance checking (ADR-0044).

Migration 1 adds ``reference_model``: one imported model, which belongs to no dataset. A model is
immutable (no UPDATE, by trigger). It leaves only by the API's ``DELETE``, while nothing names it.

The canonical document is ``Text`` and not ``jsonb``, because ``jsonb`` does not keep the bytes
that the checksum is taken of.
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from pulse.database import Base


class ReferenceModel(Base):
    __tablename__ = "reference_model"

    # uuid5 of the checksum: the same content always names the same model.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(Text)  # a label, fixed by the first import
    format_version: Mapped[int] = mapped_column(Integer)
    document: Mapped[str] = mapped_column(Text)  # the canonical document, byte for byte
    checksum: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256 of ``document``
    submitted_sha256: Mapped[str] = mapped_column(String(64))  # of the first import's body
    blocks: Mapped[int] = mapped_column(Integer)
    activities: Mapped[int] = mapped_column(Integer)  # distinct names
    states: Mapped[int] = mapped_column(Integer)
    shortest_run: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("format_version = 1", name="format_version"),
        Index("ix_reference_model_created", "created_at", "id"),
    )
