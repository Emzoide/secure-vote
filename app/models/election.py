"""
Modelo de Elección.
"""
from datetime import datetime
from enum import Enum

from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, Enum as SQLEnum
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import TimestampMixin


class ElectionStatus(str, Enum):
    """Estados de una elección."""
    DRAFT = "draft"           # En preparación
    SCHEDULED = "scheduled"   # Programada
    ACTIVE = "active"         # En curso
    PAUSED = "paused"         # Pausada temporalmente
    CLOSED = "closed"         # Cerrada (votación terminada)
    COUNTING = "counting"     # En conteo
    FINALIZED = "finalized"   # Resultados finalizados
    CANCELLED = "cancelled"   # Cancelada


class VotingMethodType(str, Enum):
    """Tipos de método de votación (para LSP en estrategias)."""
    SINGLE = "single"         # Una opción
    MULTIPLE = "multiple"     # Múltiples opciones
    RANKED = "ranked"         # Preferencias ordenadas
    APPROVAL = "approval"     # Aprobar/rechazar


class CountingStrategyType(str, Enum):
    """Tipos de estrategia de conteo (para LSP en estrategias)."""
    SIMPLE = "simple"             # Mayoría simple
    PROPORTIONAL = "proportional" # Proporcional
    RUNOFF = "runoff"             # Segunda vuelta
    RANKED_CHOICE = "ranked_choice"  # Voto preferencial


class Election(Base, TimestampMixin):
    """
    Elección o proceso electoral.

    Una elección tiene:
    - Candidatos a elegir
    - Votantes en el padrón
    - Método de votación (LSP)
    - Estrategia de conteo (LSP)
    """
    __tablename__ = "elections"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(300), nullable=False)
    description = Column(Text, nullable=True)

    # Fechas
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)

    # Configuración de votación (LSP - permite intercambiar estrategias)
    voting_method_type = Column(
        SQLEnum(VotingMethodType),
        nullable=False,
        default=VotingMethodType.SINGLE
    )
    counting_strategy_type = Column(
        SQLEnum(CountingStrategyType),
        nullable=False,
        default=CountingStrategyType.SIMPLE
    )

    # Configuración adicional
    max_choices = Column(Integer, default=1, nullable=False)  # Para votación múltiple
    requires_majority = Column(Boolean, default=False, nullable=False)
    majority_threshold = Column(Integer, default=50, nullable=False)  # Porcentaje

    # Estado
    status = Column(
        SQLEnum(ElectionStatus),
        nullable=False,
        default=ElectionStatus.DRAFT
    )

    # Metadatos
    is_public = Column(Boolean, default=True, nullable=False)
    allow_blank_votes = Column(Boolean, default=True, nullable=False)

    # Relaciones
    candidates = relationship("Candidate", back_populates="election", cascade="all, delete-orphan")
    votes = relationship("Vote", back_populates="election")
    electoral_roll = relationship("ElectoralRoll", back_populates="election")
    table_members = relationship("TableMember", back_populates="election")
    results = relationship("ElectionResult", back_populates="election")

    def is_active(self) -> bool:
        """Verifica si la elección está activa."""
        now = datetime.utcnow()
        return (
            self.status == ElectionStatus.ACTIVE and
            self.start_date <= now <= self.end_date
        )

    def can_vote(self) -> bool:
        """Verifica si se puede votar."""
        return self.status == ElectionStatus.ACTIVE and self.is_active()

    def can_finalize(self) -> bool:
        """Verifica si se puede finalizar."""
        return self.status in [ElectionStatus.CLOSED, ElectionStatus.COUNTING]

    def __repr__(self):
        return f"<Election(id={self.id}, title={self.title}, status={self.status})>"
