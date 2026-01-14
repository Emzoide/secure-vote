"""
Modelo de Voto.
"""
from datetime import datetime

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship

from app.core.database import Base


class Vote(Base):
    """
    Registro de voto emitido.

    El ballot_data es JSON flexible que depende del VotingMethod (LSP).
    Esto permite que diferentes métodos de votación almacenen
    su información de forma diferente.

    Estructuras de ballot_data según VotingMethod:
    - SingleChoice: {"candidate_id": 1}
    - MultipleChoice: {"candidate_ids": [1, 2, 3]}
    - RankedChoice: {"rankings": [{"candidate_id": 1, "rank": 1}, ...]}
    - Approval: {"approved": [1, 3], "rejected": [2]}
    """
    __tablename__ = "votes"

    id = Column(Integer, primary_key=True, index=True)
    election_id = Column(Integer, ForeignKey("elections.id"), nullable=False, index=True)
    voter_id = Column(Integer, ForeignKey("voters.id"), nullable=False, index=True)
    polling_station_id = Column(Integer, ForeignKey("polling_stations.id"), nullable=True)

    # Datos del voto (estructura flexible según método de votación)
    ballot_data = Column(JSON, nullable=False)

    # Timestamp
    voted_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Código de verificación para que el votante verifique su voto
    verification_code = Column(String(20), unique=True, nullable=False, index=True)

    # Metadatos de auditoría (no identifican el voto con el votante)
    ip_hash = Column(String(64), nullable=True)  # Hash de IP para detectar fraude

    # Relaciones
    election = relationship("Election", back_populates="votes")
    voter = relationship("Voter", back_populates="votes")
    polling_station = relationship("PollingStation", back_populates="votes")

    def __repr__(self):
        return f"<Vote(id={self.id}, election_id={self.election_id})>"
