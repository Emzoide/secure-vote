"""
Servicio de Votación.

Orquesta el proceso de autenticación y votación usando
las estrategias LSP correspondientes.
"""
from typing import Optional
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.voter import Voter
from app.models.election import Election
from app.models.electoral_roll import ElectoralRoll
from app.models.audit_log import AuditLog, EventType
from app.strategies.authentication import (
    AuthenticationStrategy,
    AuthenticationResult,
    create_authenticator
)
from app.strategies.voting import (
    VotingMethod,
    VoteResult,
    create_voting_method
)


@dataclass
class VotingSessionResult:
    """Resultado de una sesión de votación completa."""
    success: bool
    vote_result: Optional[VoteResult] = None
    auth_result: Optional[AuthenticationResult] = None
    error_message: Optional[str] = None


class VotingService:
    """
    Servicio de votación que usa LSP.

    Este servicio no conoce las implementaciones concretas de
    autenticación ni votación - solo trabaja con las interfaces.
    """

    def __init__(
        self,
        db_session: Session,
        authenticator: Optional[AuthenticationStrategy] = None,
        voting_method: Optional[VotingMethod] = None
    ):
        self.db = db_session
        self._authenticator = authenticator
        self._voting_method = voting_method

    def set_authenticator(self, authenticator: AuthenticationStrategy) -> None:
        """
        Configura el autenticador (LSP).

        Cualquier implementación de AuthenticationStrategy funciona.
        """
        self._authenticator = authenticator

    def set_voting_method(self, voting_method: VotingMethod) -> None:
        """
        Configura el método de votación (LSP).

        Cualquier implementación de VotingMethod funciona.
        """
        self._voting_method = voting_method

    def authenticate_voter(self, credentials: dict) -> AuthenticationResult:
        """
        Autentica a un votante usando la estrategia configurada.

        LSP: Funciona con cualquier AuthenticationStrategy.
        """
        if not self._authenticator:
            return AuthenticationResult(
                is_valid=False,
                error_message="Autenticador no configurado"
            )

        result = self._authenticator.authenticate(credentials)

        # Registrar intento de autenticación
        self._log_event(
            EventType.LOGIN_SUCCESS if result.is_valid else EventType.LOGIN_FAILED,
            voter_id=result.voter_id,
            details={
                'method': result.metadata.get('method', 'unknown'),
                'error': result.error_message
            }
        )

        return result

    def submit_vote(
        self,
        voter_id: int,
        election_id: int,
        ballot_data: dict,
        polling_station_id: Optional[int] = None
    ) -> VoteResult:
        """
        Procesa y registra un voto.

        LSP: Funciona con cualquier VotingMethod.
        """
        # Obtener elección
        election = self.db.query(Election).filter(
            Election.id == election_id
        ).first()

        if not election:
            return VoteResult(
                success=False,
                error_message="Elección no encontrada"
            )

        # Verificar que la elección está activa
        if not election.can_vote():
            return VoteResult(
                success=False,
                error_message="La elección no está activa"
            )

        # Verificar elegibilidad en el padrón
        roll_entry = self.db.query(ElectoralRoll).filter(
            ElectoralRoll.election_id == election_id,
            ElectoralRoll.voter_id == voter_id
        ).first()

        if not roll_entry:
            return VoteResult(
                success=False,
                error_message="Votante no registrado en el padrón para esta elección"
            )

        if not roll_entry.is_eligible_for_election():
            return VoteResult(
                success=False,
                error_message="Votante no elegible o ya participó"
            )

        # Obtener método de votación (LSP)
        voting_method = self._voting_method or create_voting_method(election)

        # Validar voto
        validation = voting_method.validate_ballot(ballot_data, election, self.db)
        if not validation.is_valid:
            return VoteResult(
                success=False,
                error_message=validation.error_message
            )

        # Emitir voto
        result = voting_method.cast_vote(
            voter_id=voter_id,
            election_id=election_id,
            ballot_data=ballot_data,
            db_session=self.db,
            polling_station_id=polling_station_id
        )

        if result.success:
            # Marcar participación en el padrón
            roll_entry.mark_participation()

            # Marcar votante como que ya votó
            voter = self.db.query(Voter).filter(Voter.id == voter_id).first()
            if voter:
                voter.mark_as_voted()

            self.db.commit()

            # Registrar voto exitoso
            self._log_event(
                EventType.VOTE_CAST,
                voter_id=voter_id,
                election_id=election_id,
                details={'verification_code': result.verification_code}
            )

        return result

    def verify_vote(
        self,
        verification_code: str,
        election_id: int
    ) -> dict:
        """
        Verifica que un voto fue registrado (sin revelar contenido).
        """
        from app.models.vote import Vote

        vote = self.db.query(Vote).filter(
            Vote.verification_code == verification_code,
            Vote.election_id == election_id
        ).first()

        if not vote:
            return {
                'verified': False,
                'message': 'Código de verificación no encontrado'
            }

        self._log_event(
            EventType.VOTE_VERIFIED,
            election_id=election_id,
            details={'verification_code': verification_code}
        )

        return {
            'verified': True,
            'voted_at': vote.voted_at.isoformat(),
            'election_id': vote.election_id
        }

    def process_complete_voting(
        self,
        credentials: dict,
        election_id: int,
        ballot_data: dict,
        auth_method: str = 'dni',
        polling_station_id: Optional[int] = None
    ) -> VotingSessionResult:
        """
        Proceso completo: autenticar y votar en una sola operación.
        """
        # Configurar autenticador si no está configurado
        if not self._authenticator:
            self._authenticator = create_authenticator(auth_method, self.db)

        # Autenticar
        auth_result = self.authenticate_voter(credentials)
        if not auth_result.is_valid:
            return VotingSessionResult(
                success=False,
                auth_result=auth_result,
                error_message=auth_result.error_message
            )

        # Votar
        vote_result = self.submit_vote(
            voter_id=auth_result.voter_id,
            election_id=election_id,
            ballot_data=ballot_data,
            polling_station_id=polling_station_id
        )

        return VotingSessionResult(
            success=vote_result.success,
            vote_result=vote_result,
            auth_result=auth_result,
            error_message=vote_result.error_message if not vote_result.success else None
        )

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
        # No commit aquí - se hace en la transacción principal
