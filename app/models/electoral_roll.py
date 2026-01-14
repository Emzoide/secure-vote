"""
Modelo del Padrón Electoral.

El padrón es el registro oficial de votantes habilitados para cada elección.
"""
from datetime import datetime

from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import TimestampMixin


class ElectoralRoll(Base, TimestampMixin):
    """
    Registro del padrón electoral para una elección específica.

    El padrón vincula votantes con elecciones, permitiendo:
    - Control de quién puede votar en cada elección
    - Registro de participación
    - Verificación de elegibilidad por elección
    """
    __tablename__ = "electoral_roll"

    id = Column(Integer, primary_key=True, index=True)
    election_id = Column(Integer, ForeignKey("elections.id"), nullable=False, index=True)
    voter_id = Column(Integer, ForeignKey("voters.id"), nullable=False, index=True)
    polling_station_id = Column(Integer, ForeignKey("polling_stations.id"), nullable=False)

    # Estado en el padrón
    is_registered = Column(Boolean, default=True, nullable=False)
    registration_date = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Tracking de participación
    has_participated = Column(Boolean, default=False, nullable=False)
    participation_time = Column(DateTime, nullable=True)

    # Orden en el padrón (número de mesa/orden)
    table_number = Column(Integer, nullable=True)
    order_in_table = Column(Integer, nullable=True)

    # Observaciones
    notes = Column(String(500), nullable=True)

    # Relaciones
    election = relationship("Election", back_populates="electoral_roll")
    voter = relationship("Voter", back_populates="electoral_roll_entries")
    polling_station = relationship("PollingStation")

    # Constraint: Un votante solo puede estar una vez por elección
    __table_args__ = (
        UniqueConstraint("election_id", "voter_id", name="uq_electoral_roll_election_voter"),
    )

    def mark_participation(self) -> None:
        """Marca que el votante participó en la elección."""
        self.has_participated = True
        self.participation_time = datetime.utcnow()

    def is_eligible_for_election(self) -> bool:
        """Verifica si está habilitado para votar en esta elección."""
        return self.is_registered and not self.has_participated

    def __repr__(self):
        return f"<ElectoralRoll(election_id={self.election_id}, voter_id={self.voter_id})>"
