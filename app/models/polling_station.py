"""
Modelo de Centro de Votación (Polling Station).
"""
from datetime import datetime

from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import TimestampMixin


class PollingStation(Base, TimestampMixin):
    """
    Centro de votación donde los votantes emiten sus votos.

    Atributos:
        - name: Nombre del centro
        - code: Código único del centro
        - address: Dirección física
        - district: Distrito electoral
        - capacity: Capacidad máxima de votantes
        - is_active: Si el centro está activo
    """
    __tablename__ = "polling_stations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    code = Column(String(20), unique=True, nullable=False, index=True)
    address = Column(Text, nullable=False)
    district = Column(String(100), nullable=False, index=True)
    city = Column(String(100), nullable=False)
    province = Column(String(100), nullable=False)
    capacity = Column(Integer, default=500, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    # Número de mesas en este centro
    table_count = Column(Integer, default=1, nullable=False)

    # Relaciones
    voters = relationship("Voter", back_populates="polling_station")
    table_members = relationship("TableMember", back_populates="polling_station")
    votes = relationship("Vote", back_populates="polling_station")

    def __repr__(self):
        return f"<PollingStation(code={self.code}, name={self.name})>"

    @property
    def full_address(self) -> str:
        """Retorna la dirección completa."""
        return f"{self.address}, {self.district}, {self.city}, {self.province}"

    def has_capacity(self, current_voters: int) -> bool:
        """Verifica si hay capacidad disponible."""
        return current_voters < self.capacity
