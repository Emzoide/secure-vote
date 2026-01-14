"""
Servicio de Gestión de Elecciones.
"""
from typing import List, Optional
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.election import Election, ElectionStatus, VotingMethodType, CountingStrategyType
from app.models.candidate import Candidate
from app.models.voter import Voter
from app.models.electoral_roll import ElectoralRoll
from app.models.polling_station import PollingStation
from app.models.audit_log import AuditLog, EventType


class ElectionService:
    """Servicio para gestionar elecciones."""

    def __init__(self, db_session: Session):
        self.db = db_session

    def create_election(
        self,
        title: str,
        start_date: datetime,
        end_date: datetime,
        description: str = "",
        voting_method: VotingMethodType = VotingMethodType.SINGLE,
        counting_strategy: CountingStrategyType = CountingStrategyType.SIMPLE,
        max_choices: int = 1,
        allow_blank_votes: bool = True
    ) -> Election:
        """Crea una nueva elección."""
        election = Election(
            title=title,
            description=description,
            start_date=start_date,
            end_date=end_date,
            voting_method_type=voting_method,
            counting_strategy_type=counting_strategy,
            max_choices=max_choices,
            allow_blank_votes=allow_blank_votes,
            status=ElectionStatus.DRAFT
        )

        self.db.add(election)
        self.db.commit()
        self.db.refresh(election)

        self._log_event(
            EventType.ELECTION_CREATED,
            election_id=election.id,
            details={'title': title}
        )

        return election

    def add_candidate(
        self,
        election_id: int,
        name: str,
        party: str = "",
        description: str = "",
        position: int = 0
    ) -> Optional[Candidate]:
        """Agrega un candidato a una elección."""
        election = self.get_election(election_id)
        if not election:
            return None

        if election.status not in [ElectionStatus.DRAFT, ElectionStatus.SCHEDULED]:
            return None

        candidate = Candidate(
            election_id=election_id,
            name=name,
            party=party,
            description=description,
            position=position
        )

        self.db.add(candidate)
        self.db.commit()
        self.db.refresh(candidate)

        self._log_event(
            EventType.CANDIDATE_ADDED,
            election_id=election_id,
            details={'candidate_name': name}
        )

        return candidate

    def register_voter_in_roll(
        self,
        election_id: int,
        voter_id: int,
        polling_station_id: int,
        table_number: Optional[int] = None
    ) -> Optional[ElectoralRoll]:
        """Registra un votante en el padrón de una elección."""
        # Verificar que existan
        election = self.get_election(election_id)
        voter = self.db.query(Voter).filter(Voter.id == voter_id).first()
        station = self.db.query(PollingStation).filter(
            PollingStation.id == polling_station_id
        ).first()

        if not election or not voter or not station:
            return None

        # Verificar que no esté ya registrado
        existing = self.db.query(ElectoralRoll).filter(
            ElectoralRoll.election_id == election_id,
            ElectoralRoll.voter_id == voter_id
        ).first()

        if existing:
            return existing

        roll_entry = ElectoralRoll(
            election_id=election_id,
            voter_id=voter_id,
            polling_station_id=polling_station_id,
            table_number=table_number
        )

        self.db.add(roll_entry)
        self.db.commit()
        self.db.refresh(roll_entry)

        self._log_event(
            EventType.VOTER_REGISTERED,
            voter_id=voter_id,
            election_id=election_id,
            details={'polling_station_id': polling_station_id}
        )

        return roll_entry

    def start_election(self, election_id: int) -> bool:
        """Inicia una elección (pasa a estado activo)."""
        election = self.get_election(election_id)
        if not election:
            return False

        if election.status not in [ElectionStatus.DRAFT, ElectionStatus.SCHEDULED]:
            return False

        # Verificar que hay candidatos
        if not election.candidates:
            return False

        election.status = ElectionStatus.ACTIVE
        self.db.commit()

        self._log_event(
            EventType.ELECTION_STARTED,
            election_id=election_id
        )

        return True

    def close_election(self, election_id: int) -> bool:
        """Cierra una elección (termina la votación)."""
        election = self.get_election(election_id)
        if not election:
            return False

        if election.status != ElectionStatus.ACTIVE:
            return False

        election.status = ElectionStatus.CLOSED
        self.db.commit()

        self._log_event(
            EventType.ELECTION_CLOSED,
            election_id=election_id
        )

        return True

    def get_election(self, election_id: int) -> Optional[Election]:
        """Obtiene una elección por ID."""
        return self.db.query(Election).filter(
            Election.id == election_id
        ).first()

    def get_active_elections(self) -> List[Election]:
        """Obtiene las elecciones activas."""
        return self.db.query(Election).filter(
            Election.status == ElectionStatus.ACTIVE
        ).all()

    def get_election_statistics(self, election_id: int) -> dict:
        """Obtiene estadísticas de una elección."""
        election = self.get_election(election_id)
        if not election:
            return {}

        # Contar en padrón
        total_in_roll = self.db.query(ElectoralRoll).filter(
            ElectoralRoll.election_id == election_id,
            ElectoralRoll.is_registered == True
        ).count()

        # Contar participación
        participated = self.db.query(ElectoralRoll).filter(
            ElectoralRoll.election_id == election_id,
            ElectoralRoll.has_participated == True
        ).count()

        # Contar votos
        from app.models.vote import Vote
        vote_count = self.db.query(Vote).filter(
            Vote.election_id == election_id
        ).count()

        participation_rate = (participated / total_in_roll * 100) if total_in_roll > 0 else 0

        return {
            'election_id': election_id,
            'status': election.status.value,
            'total_registered': total_in_roll,
            'total_participated': participated,
            'total_votes': vote_count,
            'participation_rate': round(participation_rate, 2),
            'candidates_count': len(election.candidates)
        }

    def _log_event(
        self,
        event_type: EventType,
        voter_id: Optional[int] = None,
        election_id: Optional[int] = None,
        details: Optional[dict] = None
    ) -> None:
        """Registra un evento de auditoría."""
        log = AuditLog(
            event_type=event_type,
            voter_id=voter_id,
            election_id=election_id,
            details=details
        )
        self.db.add(log)
