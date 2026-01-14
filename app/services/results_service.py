"""
Servicio de Resultados.

Usa las estrategias de conteo (LSP) para calcular resultados.
"""
from typing import Optional, List

from sqlalchemy.orm import Session

from app.models.election import Election, ElectionStatus
from app.models.vote import Vote
from app.models.election_result import ElectionResult
from app.models.audit_log import AuditLog, EventType
from app.strategies.counting import (
    CountingStrategy,
    ElectionResultData,
    create_counting_strategy
)


class ResultsService:
    """
    Servicio de resultados que usa LSP.

    Puede usar cualquier CountingStrategy sin cambiar su código.
    """

    def __init__(
        self,
        db_session: Session,
        counting_strategy: Optional[CountingStrategy] = None
    ):
        self.db = db_session
        self._counting_strategy = counting_strategy

    def set_counting_strategy(self, strategy: CountingStrategy) -> None:
        """
        Configura la estrategia de conteo (LSP).

        Cualquier implementación de CountingStrategy funciona.
        """
        self._counting_strategy = strategy

    def count_votes(self, election_id: int) -> Optional[ElectionResultData]:
        """
        Cuenta los votos de una elección.

        LSP: Funciona con cualquier CountingStrategy.
        """
        election = self.db.query(Election).filter(
            Election.id == election_id
        ).first()

        if not election:
            return None

        # Obtener votos
        votes = self.db.query(Vote).filter(
            Vote.election_id == election_id
        ).all()

        # Obtener candidatos activos
        candidates = [c for c in election.candidates if c.is_eligible()]

        # Usar estrategia configurada o crear una según la elección
        strategy = self._counting_strategy or create_counting_strategy(election)

        # Contar votos (LSP)
        result = strategy.count_votes(votes, candidates)

        return result

    def finalize_election(self, election_id: int) -> Optional[ElectionResultData]:
        """
        Finaliza una elección: cuenta votos y guarda resultados.
        """
        election = self.db.query(Election).filter(
            Election.id == election_id
        ).first()

        if not election:
            return None

        if not election.can_finalize():
            return None

        # Marcar como en conteo
        election.status = ElectionStatus.COUNTING
        self.db.commit()

        # Contar votos
        result = self.count_votes(election_id)

        if not result:
            return None

        # Guardar resultados en BD
        self._save_results(election, result)

        # Marcar como finalizada
        election.status = ElectionStatus.FINALIZED
        self.db.commit()

        self._log_event(
            EventType.ELECTION_FINALIZED,
            election_id=election_id,
            details={
                'winners': result.winners,
                'total_votes': result.total_votes,
                'strategy': result.strategy_name
            }
        )

        return result

    def get_results(self, election_id: int) -> Optional[dict]:
        """
        Obtiene los resultados guardados de una elección.
        """
        election = self.db.query(Election).filter(
            Election.id == election_id
        ).first()

        if not election:
            return None

        if election.status != ElectionStatus.FINALIZED:
            return {'error': 'Elección no finalizada'}

        # Obtener resultados guardados
        results = self.db.query(ElectionResult).filter(
            ElectionResult.election_id == election_id
        ).order_by(ElectionResult.rank).all()

        return {
            'election_id': election_id,
            'election_title': election.title,
            'status': election.status.value,
            'results': [
                {
                    'candidate_id': r.candidate_id,
                    'candidate_name': r.candidate.name,
                    'vote_count': r.vote_count,
                    'percentage': r.percentage,
                    'rank': r.rank,
                    'is_winner': r.is_winner,
                    'seats_won': r.seats_won
                }
                for r in results
            ],
            'winners': [r.candidate_id for r in results if r.is_winner]
        }

    def get_live_count(self, election_id: int) -> Optional[dict]:
        """
        Obtiene conteo en vivo (para elecciones activas).

        No guarda resultados, solo muestra el estado actual.
        """
        result = self.count_votes(election_id)

        if not result:
            return None

        return {
            'election_id': election_id,
            'total_votes': result.total_votes,
            'blank_votes': result.blank_votes,
            'results': [
                {
                    'candidate_id': r.candidate_id,
                    'candidate_name': r.candidate_name,
                    'vote_count': r.vote_count,
                    'percentage': r.percentage
                }
                for r in result.results
            ],
            'is_live': True,
            'strategy': result.strategy_name
        }

    def _save_results(
        self,
        election: Election,
        result: ElectionResultData
    ) -> None:
        """Guarda los resultados en la base de datos."""
        # Eliminar resultados anteriores si existen
        self.db.query(ElectionResult).filter(
            ElectionResult.election_id == election.id
        ).delete()

        # Guardar nuevos resultados
        for candidate_result in result.results:
            db_result = ElectionResult(
                election_id=election.id,
                candidate_id=candidate_result.candidate_id,
                vote_count=candidate_result.vote_count,
                percentage=candidate_result.percentage,
                rank=candidate_result.rank,
                is_winner=candidate_result.is_winner,
                seats_won=candidate_result.seats_won,
                advances_to_runoff=candidate_result.advances_to_runoff
            )
            self.db.add(db_result)

    def _log_event(
        self,
        event_type: EventType,
        election_id: Optional[int] = None,
        details: Optional[dict] = None
    ) -> None:
        """Registra un evento de auditoría."""
        log = AuditLog(
            event_type=event_type,
            election_id=election_id,
            details=details
        )
        self.db.add(log)
