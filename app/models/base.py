"""
Modelos base que implementan LSP (Liskov Substitution Principle).

LSP en Base de Datos:
- Las clases derivadas pueden sustituir a las clases base sin alterar el comportamiento.
- Usamos composición y clases mixin para mantener LSP.
"""
from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import Column, Integer, String, DateTime, Boolean, Enum as SQLEnum
from sqlalchemy.orm import declared_attr

from app.core.database import Base


class UserRole(str, Enum):
    """Roles de usuario en el sistema."""
    VOTER = "voter"
    TABLE_MEMBER = "table_member"
    TABLE_ADMIN = "table_admin"
    SYSTEM_ADMIN = "system_admin"


class TimestampMixin:
    """Mixin para campos de timestamp."""

    @declared_attr
    def created_at(cls):
        return Column(DateTime, default=datetime.utcnow, nullable=False)

    @declared_attr
    def updated_at(cls):
        return Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class PersonMixin:
    """
    Mixin con campos comunes de persona.

    LSP: Este mixin define el contrato que todas las "personas"
    del sistema deben cumplir.
    """

    @declared_attr
    def dni(cls):
        return Column(String(20), unique=True, nullable=False, index=True)

    @declared_attr
    def first_name(cls):
        return Column(String(100), nullable=False)

    @declared_attr
    def last_name(cls):
        return Column(String(100), nullable=False)

    @declared_attr
    def email(cls):
        return Column(String(255), nullable=True)

    @declared_attr
    def phone(cls):
        return Column(String(20), nullable=True)

    @declared_attr
    def birth_date(cls):
        return Column(DateTime, nullable=True)

    @declared_attr
    def is_active(cls):
        return Column(Boolean, default=True, nullable=False)

    @property
    def full_name(self) -> str:
        """Retorna el nombre completo."""
        return f"{self.first_name} {self.last_name}"

    def is_eligible(self) -> bool:
        """
        Verifica si la persona es elegible.

        LSP: Todas las subclases deben poder sobrescribir esto
        sin cambiar la firma del método.
        """
        return self.is_active
