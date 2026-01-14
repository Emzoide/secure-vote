"""
Modelo de Votante siguiendo LSP.

LSP: Voter implementa PersonMixin y puede ser usado donde
se espere una "persona" del sistema.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import PersonMixin, TimestampMixin, UserRole


class Voter(Base, PersonMixin, TimestampMixin):
    """
    Votante registrado en el padrón electoral.

    LSP: Implementa PersonMixin y extiende su funcionalidad
    sin modificar el contrato base.
    """
    __tablename__ = "voters"

    id = Column(Integer, primary_key=True, index=True)
    polling_station_id = Column(Integer, ForeignKey("polling_stations.id"), nullable=True)
    voter_number = Column(String(20), unique=True, nullable=True, index=True)
    role = Column(String(20), default=UserRole.VOTER.value, nullable=False)

    # Tracking de votación
    has_voted = Column(Boolean, default=False, nullable=False)
    voted_at = Column(DateTime, nullable=True)

    # Elegibilidad específica de votante
    is_eligible_voter = Column(Boolean, default=True, nullable=False)

    # Relaciones
    polling_station = relationship("PollingStation", back_populates="voters")
    credentials = relationship("VoterCredential", back_populates="voter", uselist=False)
    votes = relationship("Vote", back_populates="voter")
    electoral_roll_entries = relationship("ElectoralRoll", back_populates="voter")

    def is_eligible(self) -> bool:
        """
        LSP: Sobrescribe el método base con reglas adicionales.

        El votante es elegible si:
        - Está activo (herencia de PersonMixin)
        - Tiene elegibilidad de votante
        - No ha votado aún
        """
        return self.is_active and self.is_eligible_voter and not self.has_voted

    def mark_as_voted(self) -> None:
        """Marca al votante como que ya votó."""
        self.has_voted = True
        self.voted_at = datetime.utcnow()

    def __repr__(self):
        return f"<Voter(dni={self.dni}, name={self.full_name})>"


class VoterCredential(Base, TimestampMixin):
    """
    Credenciales de acceso para autenticación por usuario/contraseña.
    """
    __tablename__ = "voter_credentials"

    id = Column(Integer, primary_key=True, index=True)
    voter_id = Column(Integer, ForeignKey("voters.id"), unique=True, nullable=False)
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    last_login = Column(DateTime, nullable=True)
    failed_attempts = Column(Integer, default=0, nullable=False)
    is_locked = Column(Boolean, default=False, nullable=False)

    # Relación
    voter = relationship("Voter", back_populates="credentials")

    def increment_failed_attempts(self) -> None:
        """Incrementa intentos fallidos y bloquea si excede límite."""
        self.failed_attempts += 1
        if self.failed_attempts >= 5:
            self.is_locked = True

    def reset_failed_attempts(self) -> None:
        """Resetea intentos fallidos tras login exitoso."""
        self.failed_attempts = 0
        self.is_locked = False
        self.last_login = datetime.utcnow()
