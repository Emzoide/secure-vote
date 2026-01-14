"""
Pruebas de conexión a la base de datos.
"""
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models.voter import Voter
from app.models.polling_station import PollingStation
from app.models.base import UserRole


class TestDatabaseConnection:
    """Pruebas de conexión básica a la BD."""

    def test_session_creation(self, db_session):
        """Verifica que se puede crear una sesión."""
        assert db_session is not None
        assert isinstance(db_session, Session)

    def test_execute_query(self, db_session):
        """Verifica que se pueden ejecutar queries."""
        result = db_session.execute(text("SELECT 1")).scalar()
        assert result == 1

    def test_tables_created(self, db_engine):
        """Verifica que las tablas se crean correctamente."""
        # Obtener nombres de tablas
        from sqlalchemy import inspect
        inspector = inspect(db_engine)
        tables = inspector.get_table_names()

        # Verificar tablas principales
        expected_tables = [
            'persons',
            'voters',
            'voter_credentials',
            'polling_stations',
            'electoral_roll',
            'table_members',
            'table_administrators',
            'elections',
            'candidates',
            'votes',
            'election_results',
            'audit_logs'
        ]

        for table in expected_tables:
            assert table in tables, f"Tabla '{table}' no encontrada"


class TestPollingStationModel:
    """Pruebas del modelo PollingStation."""

    def test_create_polling_station(self, db_session):
        """Verifica la creación de un centro de votación."""
        station = PollingStation(
            name="Centro Test",
            code="CT-001",
            address="Calle Test 123",
            district="Test District",
            city="Test City",
            province="Test Province",
            capacity=100
        )

        db_session.add(station)
        db_session.commit()
        db_session.refresh(station)

        assert station.id is not None
        assert station.name == "Centro Test"
        assert station.code == "CT-001"
        assert station.is_active is True

    def test_polling_station_full_address(self, polling_station):
        """Verifica la propiedad full_address."""
        expected = f"{polling_station.address}, {polling_station.district}, {polling_station.city}, {polling_station.province}"
        assert polling_station.full_address == expected

    def test_polling_station_capacity(self, polling_station):
        """Verifica el método has_capacity."""
        assert polling_station.has_capacity(100) is True
        assert polling_station.has_capacity(500) is False
        assert polling_station.has_capacity(499) is True


class TestVoterModel:
    """Pruebas del modelo Voter."""

    def test_create_voter(self, db_session, polling_station):
        """Verifica la creación de un votante."""
        voter = Voter(
            dni="99887766",
            first_name="Test",
            last_name="User",
            email="test@example.com",
            role=UserRole.VOTER,
            polling_station_id=polling_station.id
        )

        db_session.add(voter)
        db_session.commit()
        db_session.refresh(voter)

        assert voter.id is not None
        assert voter.dni == "99887766"
        assert voter.is_eligible() is True
        assert voter.has_voted is False

    def test_voter_full_name(self, sample_voter):
        """Verifica la propiedad full_name."""
        assert sample_voter.full_name == "Juan Pérez"

    def test_voter_eligibility(self, sample_voter):
        """Verifica la elegibilidad del votante."""
        assert sample_voter.is_eligible() is True

        # Marcar como votado
        sample_voter.mark_as_voted()
        assert sample_voter.is_eligible() is False
        assert sample_voter.has_voted is True
        assert sample_voter.voted_at is not None

    def test_voter_not_eligible_if_inactive(self, sample_voter):
        """Verifica que un votante inactivo no es elegible."""
        sample_voter.is_active = False
        assert sample_voter.is_eligible() is False


class TestVoterCredentials:
    """Pruebas del modelo VoterCredential."""

    def test_create_credentials(self, voter_with_credentials, db_session):
        """Verifica la creación de credenciales."""
        from app.models.voter import VoterCredential

        cred = db_session.query(VoterCredential).filter(
            VoterCredential.voter_id == voter_with_credentials.id
        ).first()

        assert cred is not None
        assert cred.username == "juanperez"
        assert cred.password_hash is not None
        assert cred.is_locked is False

    def test_failed_attempts_lock(self, voter_with_credentials, db_session):
        """Verifica el bloqueo por intentos fallidos."""
        from app.models.voter import VoterCredential

        cred = db_session.query(VoterCredential).filter(
            VoterCredential.voter_id == voter_with_credentials.id
        ).first()

        # Simular 5 intentos fallidos
        for _ in range(5):
            cred.increment_failed_attempts()

        assert cred.failed_attempts == 5
        assert cred.is_locked is True

        # Resetear
        cred.reset_failed_attempts()
        assert cred.failed_attempts == 0
        assert cred.is_locked is False


class TestElectionModel:
    """Pruebas del modelo Election."""

    def test_create_election(self, sample_election):
        """Verifica la creación de una elección."""
        assert sample_election.id is not None
        assert sample_election.title == "Elección Municipal 2024"
        assert sample_election.is_active() is True
        assert sample_election.can_vote() is True

    def test_election_with_candidates(self, election_with_candidates):
        """Verifica una elección con candidatos."""
        election, candidates = election_with_candidates

        assert len(candidates) == 3
        assert candidates[0].name == "Candidato A"
        assert all(c.election_id == election.id for c in candidates)


class TestElectoralRoll:
    """Pruebas del modelo ElectoralRoll (Padrón)."""

    def test_register_in_roll(self, voter_in_roll):
        """Verifica el registro en el padrón."""
        assert voter_in_roll.id is not None
        assert voter_in_roll.is_registered is True
        assert voter_in_roll.has_participated is False
        assert voter_in_roll.is_eligible_for_election() is True

    def test_mark_participation(self, voter_in_roll):
        """Verifica marcar participación."""
        voter_in_roll.mark_participation()

        assert voter_in_roll.has_participated is True
        assert voter_in_roll.participation_time is not None
        assert voter_in_roll.is_eligible_for_election() is False


class TestTableMemberLSP:
    """Pruebas de LSP para TableMember y TableAdministrator."""

    def test_table_member_creation(self, table_member):
        """Verifica la creación de un miembro de mesa."""
        from app.models.table_member import TableMemberRole
        assert table_member.id is not None
        assert table_member.table_role == TableMemberRole.PRESIDENT.value
        assert table_member.is_trained is True

    def test_table_member_permissions(self, table_member):
        """Verifica los permisos de un miembro de mesa."""
        permissions = table_member.get_permissions()

        assert "verify_voter" in permissions
        assert "view_electoral_roll" in permissions
        # Presidente tiene permisos adicionales
        assert "sign_acts" in permissions
        assert "resolve_incidents" in permissions

    def test_table_administrator_creation(self, table_administrator):
        """Verifica la creación de un administrador de mesa."""
        assert table_administrator.id is not None
        assert table_administrator.system_access_level == 2
        assert table_administrator.can_generate_reports is True

    def test_table_administrator_lsp_permissions(self, table_administrator):
        """
        Verifica LSP: TableAdministrator extiende permisos de TableMember.

        El administrador debe tener TODOS los permisos de un miembro
        de mesa MÁS sus propios permisos administrativos.
        """
        permissions = table_administrator.get_permissions()

        # Permisos base de TableMember (LSP)
        assert "verify_voter" in permissions
        assert "view_electoral_roll" in permissions

        # Permisos adicionales de administrador
        assert "manage_tables" in permissions
        assert "view_all_tables" in permissions
        assert "configure_polling_station" in permissions
        assert "generate_reports" in permissions

        # Nivel 2 tiene acceso a logs
        assert "view_audit_logs" in permissions

    def test_table_administrator_manages_tables(self, table_administrator):
        """Verifica la gestión de mesas."""
        managed = table_administrator.get_managed_table_numbers()

        assert 1 in managed
        assert 2 in managed
        assert 3 in managed
        assert table_administrator.can_manage_table(1) is True
        assert table_administrator.can_manage_table(5) is False

    def test_lsp_substitution(self, table_member, table_administrator, db_session):
        """
        Verifica que TableAdministrator puede sustituir a TableMember.

        LSP: Cualquier código que funcione con TableMember
        debe funcionar también con TableAdministrator.
        """
        from app.models.table_member import TableMember

        def verify_and_get_permissions(member: TableMember) -> list:
            """Función que espera TableMember pero acepta subclases (LSP)."""
            if member.is_eligible():
                return member.get_permissions()
            return []

        # Funciona con TableMember
        member_permissions = verify_and_get_permissions(table_member)
        assert "verify_voter" in member_permissions

        # Funciona IGUAL con TableAdministrator (LSP)
        admin_permissions = verify_and_get_permissions(table_administrator)
        assert "verify_voter" in admin_permissions
        # Y tiene más permisos
        assert "manage_tables" in admin_permissions
