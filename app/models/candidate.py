"""
Modelo de Candidato.
"""
from sqlalchemy import Column, Integer, String, Text, ForeignKey, Boolean
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import TimestampMixin


class Candidate(Base, TimestampMixin):
    """
    Candidato en una elección.
    """
    __tablename__ = "candidates"

    id = Column(Integer, primary_key=True, index=True)
    election_id = Column(Integer, ForeignKey("elections.id"), nullable=False, index=True)

    # Información del candidato
    name = Column(String(200), nullable=False)
    party = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    photo_url = Column(String(500), nullable=True)

    # Posición en la boleta
    position = Column(Integer, default=0, nullable=False)
    ballot_number = Column(Integer, nullable=True)  # Número en la boleta

    # Estado
    is_active = Column(Boolean, default=True, nullable=False)
    is_disqualified = Column(Boolean, default=False, nullable=False)
    disqualification_reason = Column(String(500), nullable=True)

    # Relaciones
    election = relationship("Election", back_populates="candidates")
    results = relationship("ElectionResult", back_populates="candidate")

    def is_eligible(self) -> bool:
        """Verifica si el candidato es elegible."""
        return self.is_active and not self.is_disqualified

    def __repr__(self):
        return f"<Candidate(id={self.id}, name={self.name}, party={self.party})>"
