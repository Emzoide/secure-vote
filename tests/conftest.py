"""
Configuración de pytest y fixtures para pruebas.
"""
import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.security import get_password_hash

# Importar TODOS los modelos en orden correcto para registrarlos
from app.models.polling_station import PollingStation
from app.models.election import Election
from app.models.voter import Voter, VoterCredential
from app.models.electoral_roll import ElectoralRoll
from app.models.table_member import TableMember, TableAdministrator
from app.models.candidate import Candidate
from app.models.vote import Vote
from app.models.election_result import ElectionResult
from app.models.audit_log import AuditLog


# Base de datos en memoria para tests
TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture(scope="function")
def db_engine():
    """Crea un engine de BD para cada test."""
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db_session(db_engine):
    """Crea una sesión de BD para cada test."""
    SessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=db_engine
    )
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def polling_station(db_session):
    """Crea un centro de votación de prueba."""
    station = PollingStation(
        name="Centro Electoral Principal",
        code="CEP-001",
        address="Av. Principal 123",
        district="Centro",
        city="Lima",
        province="Lima",
        capacity=500
    )
    db_session.add(station)
    db_session.commit()
    db_session.refresh(station)
    return station


@pytest.fixture
def sample_voter(db_session, polling_station):
    """Crea un votante de prueba."""
    from app.models.base import UserRole

    voter = Voter(
        dni="12345678",
        first_name="Juan",
        last_name="Pérez",
        email="juan@example.com",
        phone="999888777",
        birth_date=datetime(1990, 5, 15),
        role=UserRole.VOTER.value,
        polling_station_id=polling_station.id
    )
    db_session.add(voter)
    db_session.commit()
    db_session.refresh(voter)
    return voter


@pytest.fixture
def voter_with_credentials(db_session, sample_voter):
    """Crea un votante con credenciales."""
    credential = VoterCredential(
        voter_id=sample_voter.id,
        username="juanperez",
        password_hash=get_password_hash("password123")
    )
    db_session.add(credential)
    db_session.commit()
    db_session.refresh(credential)
    return sample_voter


@pytest.fixture
def sample_election(db_session):
    """Crea una elección de prueba."""
    from app.models.election import ElectionStatus, VotingMethodType, CountingStrategyType

    election = Election(
        title="Elección Municipal 2024",
        description="Elección de alcalde",
        start_date=datetime.utcnow() - timedelta(hours=1),
        end_date=datetime.utcnow() + timedelta(days=1),
        voting_method_type=VotingMethodType.SINGLE,
        counting_strategy_type=CountingStrategyType.SIMPLE,
        status=ElectionStatus.ACTIVE,
        allow_blank_votes=True
    )
    db_session.add(election)
    db_session.commit()
    db_session.refresh(election)
    return election


@pytest.fixture
def election_with_candidates(db_session, sample_election):
    """Crea una elección con candidatos."""
    candidates = [
        Candidate(
            election_id=sample_election.id,
            name="Candidato A",
            party="Partido Azul",
            position=1
        ),
        Candidate(
            election_id=sample_election.id,
            name="Candidato B",
            party="Partido Rojo",
            position=2
        ),
        Candidate(
            election_id=sample_election.id,
            name="Candidato C",
            party="Partido Verde",
            position=3
        )
    ]
    for c in candidates:
        db_session.add(c)
    db_session.commit()

    for c in candidates:
        db_session.refresh(c)

    return sample_election, candidates


@pytest.fixture
def voter_in_roll(db_session, sample_voter, sample_election, polling_station):
    """Registra un votante en el padrón."""
    roll_entry = ElectoralRoll(
        election_id=sample_election.id,
        voter_id=sample_voter.id,
        polling_station_id=polling_station.id,
        table_number=1
    )
    db_session.add(roll_entry)
    db_session.commit()
    db_session.refresh(roll_entry)
    return roll_entry


@pytest.fixture
def table_member(db_session, polling_station):
    """Crea un miembro de mesa de prueba."""
    from app.models.table_member import TableMemberRole
    from app.models.base import UserRole

    member = TableMember(
        dni="87654321",
        first_name="María",
        last_name="García",
        email="maria@example.com",
        role=UserRole.TABLE_MEMBER.value,
        polling_station_id=polling_station.id,
        table_role=TableMemberRole.PRESIDENT.value,
        table_number=1,
        is_trained=True
    )
    db_session.add(member)
    db_session.commit()
    db_session.refresh(member)
    return member


@pytest.fixture
def table_administrator(db_session, polling_station):
    """Crea un administrador de mesa de prueba."""
    admin = TableAdministrator(
        dni="11223344",
        first_name="Carlos",
        last_name="López",
        email="carlos@example.com",
        polling_station_id=polling_station.id,
        is_trained=True,
        system_access_level=2,
        can_generate_reports=True,
        assigned_tables="1,2,3"
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    return admin
