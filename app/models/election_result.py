"""
Modelo de Resultados de Elección.
"""
from sqlalchemy import Column, Integer, Float, Boolean, ForeignKey
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import TimestampMixin


class ElectionResult(Base, TimestampMixin):
    """
    Resultado de un candidato en una elección.

    Se genera al finalizar el conteo usando la CountingStrategy (LSP).
    """
    __tablename__ = "election_results"

    id = Column(Integer, primary_key=True, index=True)
    election_id = Column(Integer, ForeignKey("elections.id"), nullable=False, index=True)
    candidate_id = Column(Integer, ForeignKey("candidates.id"), nullable=False, index=True)

    # Resultados
    vote_count = Column(Integer, default=0, nullable=False)
    percentage = Column(Float, default=0.0, nullable=False)

    # Para sistemas proporcionales
    seats_won = Column(Integer, default=0, nullable=True)

    # Ranking
    rank = Column(Integer, default=0, nullable=False)
    is_winner = Column(Boolean, default=False, nullable=False)

    # Para segunda vuelta
    advances_to_runoff = Column(Boolean, default=False, nullable=False)

    # Relaciones
    election = relationship("Election", back_populates="results")
    candidate = relationship("Candidate", back_populates="results")

    def __repr__(self):
        return f"<ElectionResult(candidate_id={self.candidate_id}, votes={self.vote_count})>"
