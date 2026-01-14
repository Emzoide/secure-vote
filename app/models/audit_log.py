"""
Modelo de Log de Auditoría.
"""
from datetime import datetime
from enum import Enum

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, JSON, Enum as SQLEnum

from app.core.database import Base


class EventType(str, Enum):
    """Tipos de eventos auditables."""
    # Autenticación
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"

    # Votación
    VOTE_CAST = "vote_cast"
    VOTE_VERIFIED = "vote_verified"

    # Elecciones
    ELECTION_CREATED = "election_created"
    ELECTION_STARTED = "election_started"
    ELECTION_PAUSED = "election_paused"
    ELECTION_CLOSED = "election_closed"
    ELECTION_FINALIZED = "election_finalized"

    # Administración
    CANDIDATE_ADDED = "candidate_added"
    CANDIDATE_REMOVED = "candidate_removed"
    VOTER_REGISTERED = "voter_registered"
    VOTER_REMOVED = "voter_removed"

    # Mesa
    TABLE_OPENED = "table_opened"
    TABLE_CLOSED = "table_closed"
    MEMBER_ASSIGNED = "member_assigned"

    # Sistema
    SETTINGS_CHANGED = "settings_changed"
    ERROR_OCCURRED = "error_occurred"


class AuditLog(Base):
    """
    Registro de auditoría para trazabilidad del sistema.

    Almacena todos los eventos importantes del sistema
    para auditoría y seguridad.
    """
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    # Tipo de evento
    event_type = Column(SQLEnum(EventType), nullable=False, index=True)

    # Referencias opcionales
    # Referencias opcionales
    member_id = Column(Integer, ForeignKey("table_members.id"), nullable=True)
    voter_id = Column(Integer, ForeignKey("voters.id"), nullable=True)
    election_id = Column(Integer, ForeignKey("elections.id"), nullable=True)
    polling_station_id = Column(Integer, ForeignKey("polling_stations.id"), nullable=True)

    # Detalles del evento
    details = Column(JSON, nullable=True)

    # Información de red
    ip_address = Column(String(45), nullable=True)  # IPv6 compatible
    user_agent = Column(String(500), nullable=True)

    # Resultado
    success = Column(String(10), default="true", nullable=False)
    error_message = Column(String(500), nullable=True)

    def __repr__(self):
        return f"<AuditLog(id={self.id}, event={self.event_type}, time={self.timestamp})>"
