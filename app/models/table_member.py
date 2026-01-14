"""
Modelos de Miembros de Mesa siguiendo LSP.

LSP: TableAdministrator extiende TableMember y puede sustituirlo
en cualquier contexto sin alterar el comportamiento esperado.
"""
from datetime import datetime
from enum import Enum
from typing import List

from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.base import PersonMixin, TimestampMixin, UserRole


class TableMemberRole(str, Enum):
    """Roles dentro de la mesa de votación."""
    PRESIDENT = "president"
    SECRETARY = "secretary"
    VOCAL = "vocal"
    ALTERNATE = "alternate"
    ADMINISTRATOR = "administrator"


class TableMember(Base, PersonMixin, TimestampMixin):
    """
    Miembro de mesa electoral.

    LSP: Implementa PersonMixin. Cualquier TableMember puede
    usarse donde se espere una "persona" del sistema.
    """
    __tablename__ = "table_members"

    id = Column(Integer, primary_key=True, index=True)
    polling_station_id = Column(Integer, ForeignKey("polling_stations.id"), nullable=False)
    election_id = Column(Integer, ForeignKey("elections.id"), nullable=True)
    role = Column(String(20), default=UserRole.TABLE_MEMBER.value, nullable=False)

    # Rol en la mesa
    table_role = Column(String(20), nullable=False, default=TableMemberRole.VOCAL.value)
    table_number = Column(Integer, nullable=True)

    # Estado
    is_trained = Column(Boolean, default=False, nullable=False)
    training_date = Column(DateTime, nullable=True)
    attendance_confirmed = Column(Boolean, default=False, nullable=False)
    attendance_time = Column(DateTime, nullable=True)

    # Discriminador para herencia (Single Table Inheritance)
    member_type = Column(String(50), default="member")

    __mapper_args__ = {
        "polymorphic_identity": "member",
        "polymorphic_on": member_type
    }

    # Relaciones
    polling_station = relationship("PollingStation", back_populates="table_members")
    election = relationship("Election", back_populates="table_members")

    def is_eligible(self) -> bool:
        """LSP: Sobrescribe verificando requisitos de miembro de mesa."""
        return self.is_active and self.is_trained

    def can_verify_voters(self) -> bool:
        """Verifica si puede verificar votantes."""
        return self.is_eligible() and self.attendance_confirmed

    def confirm_attendance(self) -> None:
        """Confirma asistencia a la mesa."""
        self.attendance_confirmed = True
        self.attendance_time = datetime.utcnow()

    def get_permissions(self) -> List[str]:
        """
        Retorna permisos según el rol.

        LSP: Este método define el contrato de permisos que
        las subclases pueden extender (no reducir).
        """
        base_permissions = ["verify_voter", "view_electoral_roll"]

        if self.table_role == TableMemberRole.PRESIDENT.value:
            base_permissions.extend(["sign_acts", "resolve_incidents"])
        elif self.table_role == TableMemberRole.SECRETARY.value:
            base_permissions.extend(["sign_acts", "record_votes"])

        return base_permissions

    def __repr__(self):
        return f"<TableMember(dni={self.dni}, role={self.table_role})>"


class TableAdministrator(TableMember):
    """
    Administrador de mesa con permisos extendidos.

    LSP: Extiende TableMember añadiendo capacidades sin
    eliminar ninguna existente. Puede sustituir a TableMember
    en cualquier contexto.
    """
    # Campos adicionales para administrador
    can_manage_multiple_tables = Column(Boolean, default=True, nullable=True)
    assigned_tables = Column(String(100), nullable=True)
    supervisor_id = Column(Integer, nullable=True)
    system_access_level = Column(Integer, default=1, nullable=True)
    can_generate_reports = Column(Boolean, default=True, nullable=True)
    can_modify_settings = Column(Boolean, default=False, nullable=True)

    __mapper_args__ = {
        "polymorphic_identity": "administrator"
    }

    def __init__(self, **kwargs):
        # Asegurar valores por defecto para admin
        kwargs.setdefault('table_role', TableMemberRole.ADMINISTRATOR.value)
        kwargs.setdefault('role', UserRole.TABLE_ADMIN.value)
        kwargs.setdefault('can_manage_multiple_tables', True)
        kwargs.setdefault('system_access_level', 1)
        kwargs.setdefault('can_generate_reports', True)
        kwargs.setdefault('can_modify_settings', False)
        super().__init__(**kwargs)

    def get_permissions(self) -> List[str]:
        """
        LSP: Extiende permisos de TableMember.

        IMPORTANTE: Nunca reducimos permisos, solo añadimos.
        """
        # Obtener permisos base de TableMember
        permissions = super().get_permissions()

        # Añadir permisos de administrador
        admin_permissions = [
            "manage_tables",
            "view_all_tables",
            "configure_polling_station",
            "resolve_technical_issues"
        ]

        if self.can_generate_reports:
            admin_permissions.append("generate_reports")

        if self.can_modify_settings:
            admin_permissions.append("modify_settings")

        if self.system_access_level and self.system_access_level >= 2:
            admin_permissions.append("view_audit_logs")

        if self.system_access_level and self.system_access_level >= 3:
            admin_permissions.append("system_administration")

        permissions.extend(admin_permissions)
        return permissions

    def get_managed_table_numbers(self) -> List[int]:
        """Retorna la lista de mesas que administra."""
        if not self.assigned_tables:
            return []
        return [int(t.strip()) for t in self.assigned_tables.split(",") if t.strip()]

    def can_manage_table(self, table_number: int) -> bool:
        """Verifica si puede administrar una mesa específica."""
        if self.can_manage_multiple_tables:
            managed = self.get_managed_table_numbers()
            return not managed or table_number in managed
        return False

    def __repr__(self):
        return f"<TableAdministrator(dni={self.dni}, level={self.system_access_level})>"
