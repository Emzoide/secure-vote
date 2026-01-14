"""
Estrategias de Votación siguiendo LSP.

LSP (Liskov Substitution Principle):
- SingleChoiceVoting, MultipleChoiceVoting, RankedChoiceVoting
  pueden sustituirse entre sí donde se use VotingMethod.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, List, Any
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.election import Election
from app.models.candidate import Candidate
from app.models.vote import Vote
from app.core.security import generate_verification_code


@dataclass
class VoteValidationResult:
    """Resultado de validación de voto."""
    is_valid: bool
    error_message: Optional[str] = None
    warnings: List[str] = field(default_factory=list)


@dataclass
class VoteResult:
    """Resultado de emisión de voto."""
    success: bool
    vote_id: Optional[int] = None
    verification_code: Optional[str] = None
    error_message: Optional[str] = None
    voted_at: Optional[datetime] = None


class VotingMethod(ABC):
    """
    Clase base abstracta para métodos de votación.

    LSP Contract:
    -------------
    1. Todas las subclases DEBEN implementar validate_ballot y cast_vote
    2. validate_ballot NO modifica la base de datos
    3. cast_vote crea exactamente un registro de voto si es exitoso
    4. Todas retornan los mismos tipos de resultado

    Uso con LSP:
    ------------
    def submit_vote(voter_id: int, ballot: dict, method: VotingMethod):
        validation = method.validate_ballot(ballot, election)
        if not validation.is_valid:
            return {"error": validation.error_message}
        return method.cast_vote(voter_id, election_id, ballot, db)

    # Todos estos funcionan sin cambiar el código:
    submit_vote(voter_id, ballot, SingleChoiceVoting())
    submit_vote(voter_id, ballot, MultipleChoiceVoting(max_choices=3))
    submit_vote(voter_id, ballot, RankedChoiceVoting())
    """

    @abstractmethod
    def validate_ballot(
        self,
        ballot_data: dict,
        election: Election,
        db_session: Session
    ) -> VoteValidationResult:
        """
        Valida que el voto cumpla las reglas del método.

        Args:
            ballot_data: Datos del voto a validar
            election: Elección donde se vota
            db_session: Sesión de BD para consultas

        Returns:
            VoteValidationResult con el resultado de validación

        LSP: Pre-condición: ballot_data es dict, election existe
             Post-condición: Retorna resultado sin modificar BD
        """
        pass

    @abstractmethod
    def cast_vote(
        self,
        voter_id: int,
        election_id: int,
        ballot_data: dict,
        db_session: Session,
        polling_station_id: Optional[int] = None
    ) -> VoteResult:
        """
        Registra el voto en la base de datos.

        Args:
            voter_id: ID del votante
            election_id: ID de la elección
            ballot_data: Datos del voto validados
            db_session: Sesión de BD
            polling_station_id: ID del centro de votación (opcional)

        Returns:
            VoteResult con el resultado del registro

        LSP: Pre-condición: ballot_data es válido, voter no ha votado
             Post-condición: Voto registrado o error retornado
        """
        pass

    @abstractmethod
    def get_ballot_structure(self) -> dict:
        """
        Retorna la estructura esperada del ballot_data.

        Returns:
            Diccionario describiendo la estructura del voto
        """
        pass

    def _check_existing_vote(
        self,
        voter_id: int,
        election_id: int,
        db_session: Session
    ) -> Optional[VoteResult]:
        """
        Verifica si el votante ya votó en esta elección.

        Returns:
            VoteResult con error si ya votó, None si puede votar
        """
        existing = db_session.query(Vote).filter(
            Vote.voter_id == voter_id,
            Vote.election_id == election_id
        ).first()

        if existing:
            return VoteResult(
                success=False,
                error_message="Ya ha emitido su voto en esta elección"
            )
        return None

    def _create_vote(
        self,
        voter_id: int,
        election_id: int,
        ballot_data: dict,
        db_session: Session,
        polling_station_id: Optional[int] = None
    ) -> VoteResult:
        """
        Crea el registro de voto en la base de datos.

        Método común usado por todas las subclases.
        """
        verification_code = generate_verification_code()
        voted_at = datetime.utcnow()

        vote = Vote(
            election_id=election_id,
            voter_id=voter_id,
            ballot_data=ballot_data,
            voted_at=voted_at,
            verification_code=verification_code,
            polling_station_id=polling_station_id
        )

        db_session.add(vote)
        db_session.commit()
        db_session.refresh(vote)

        return VoteResult(
            success=True,
            vote_id=vote.id,
            verification_code=verification_code,
            voted_at=voted_at
        )


class SingleChoiceVoting(VotingMethod):
    """
    Votación de una sola opción (mayoría simple).

    ballot_data esperado: {"candidate_id": int}
    """

    def validate_ballot(
        self,
        ballot_data: dict,
        election: Election,
        db_session: Session
    ) -> VoteValidationResult:
        candidate_id = ballot_data.get('candidate_id')

        # Verificar que hay selección
        if candidate_id is None:
            if election.allow_blank_votes:
                return VoteValidationResult(
                    is_valid=True,
                    warnings=["Voto en blanco"]
                )
            return VoteValidationResult(
                is_valid=False,
                error_message="Debe seleccionar un candidato"
            )

        # Verificar que el candidato existe y está activo
        candidate = db_session.query(Candidate).filter(
            Candidate.id == candidate_id,
            Candidate.election_id == election.id,
            Candidate.is_active == True,
            Candidate.is_disqualified == False
        ).first()

        if not candidate:
            return VoteValidationResult(
                is_valid=False,
                error_message="Candidato no válido para esta elección"
            )

        return VoteValidationResult(is_valid=True)

    def cast_vote(
        self,
        voter_id: int,
        election_id: int,
        ballot_data: dict,
        db_session: Session,
        polling_station_id: Optional[int] = None
    ) -> VoteResult:
        # Verificar voto existente
        existing = self._check_existing_vote(voter_id, election_id, db_session)
        if existing:
            return existing

        return self._create_vote(
            voter_id, election_id, ballot_data, db_session, polling_station_id
        )

    def get_ballot_structure(self) -> dict:
        return {
            "type": "single_choice",
            "fields": {
                "candidate_id": {
                    "type": "integer",
                    "required": False,
                    "description": "ID del candidato seleccionado (null para voto en blanco)"
                }
            }
        }


class MultipleChoiceVoting(VotingMethod):
    """
    Votación de múltiples opciones.

    ballot_data esperado: {"candidate_ids": [int, int, ...]}
    """

    def __init__(self, max_choices: int = 3, min_choices: int = 1):
        self.max_choices = max_choices
        self.min_choices = min_choices

    def validate_ballot(
        self,
        ballot_data: dict,
        election: Election,
        db_session: Session
    ) -> VoteValidationResult:
        candidate_ids = ballot_data.get('candidate_ids', [])

        # Verificar mínimo de selecciones
        if len(candidate_ids) < self.min_choices:
            if election.allow_blank_votes and len(candidate_ids) == 0:
                return VoteValidationResult(
                    is_valid=True,
                    warnings=["Voto en blanco"]
                )
            return VoteValidationResult(
                is_valid=False,
                error_message=f"Debe seleccionar al menos {self.min_choices} candidato(s)"
            )

        # Verificar máximo de selecciones
        if len(candidate_ids) > self.max_choices:
            return VoteValidationResult(
                is_valid=False,
                error_message=f"Máximo {self.max_choices} candidatos permitidos"
            )

        # Verificar duplicados
        if len(candidate_ids) != len(set(candidate_ids)):
            return VoteValidationResult(
                is_valid=False,
                error_message="No puede seleccionar el mismo candidato múltiples veces"
            )

        # Verificar que todos los candidatos son válidos
        valid_candidates = db_session.query(Candidate).filter(
            Candidate.id.in_(candidate_ids),
            Candidate.election_id == election.id,
            Candidate.is_active == True,
            Candidate.is_disqualified == False
        ).count()

        if valid_candidates != len(candidate_ids):
            return VoteValidationResult(
                is_valid=False,
                error_message="Uno o más candidatos no son válidos"
            )

        return VoteValidationResult(is_valid=True)

    def cast_vote(
        self,
        voter_id: int,
        election_id: int,
        ballot_data: dict,
        db_session: Session,
        polling_station_id: Optional[int] = None
    ) -> VoteResult:
        existing = self._check_existing_vote(voter_id, election_id, db_session)
        if existing:
            return existing

        return self._create_vote(
            voter_id, election_id, ballot_data, db_session, polling_station_id
        )

    def get_ballot_structure(self) -> dict:
        return {
            "type": "multiple_choice",
            "fields": {
                "candidate_ids": {
                    "type": "array[integer]",
                    "min_items": self.min_choices,
                    "max_items": self.max_choices,
                    "description": f"Lista de IDs de candidatos ({self.min_choices}-{self.max_choices})"
                }
            }
        }


class RankedChoiceVoting(VotingMethod):
    """
    Votación por preferencias ordenadas (voto preferencial).

    ballot_data esperado: {
        "rankings": [
            {"candidate_id": int, "rank": int},
            ...
        ]
    }
    """

    def __init__(self, require_full_ranking: bool = False):
        self.require_full_ranking = require_full_ranking

    def validate_ballot(
        self,
        ballot_data: dict,
        election: Election,
        db_session: Session
    ) -> VoteValidationResult:
        rankings = ballot_data.get('rankings', [])

        # Verificar que hay al menos un ranking
        if not rankings:
            if election.allow_blank_votes:
                return VoteValidationResult(
                    is_valid=True,
                    warnings=["Voto en blanco"]
                )
            return VoteValidationResult(
                is_valid=False,
                error_message="Debe ordenar al menos un candidato"
            )

        # Si se requiere ranking completo, verificar
        if self.require_full_ranking:
            candidate_count = db_session.query(Candidate).filter(
                Candidate.election_id == election.id,
                Candidate.is_active == True
            ).count()

            if len(rankings) != candidate_count:
                return VoteValidationResult(
                    is_valid=False,
                    error_message=f"Debe ordenar todos los {candidate_count} candidatos"
                )

        # Extraer y validar ranks
        try:
            ranks = sorted([r['rank'] for r in rankings])
            candidate_ids = [r['candidate_id'] for r in rankings]
        except (KeyError, TypeError):
            return VoteValidationResult(
                is_valid=False,
                error_message="Formato de ranking inválido"
            )

        # Verificar que los ranks son consecutivos desde 1
        expected_ranks = list(range(1, len(rankings) + 1))
        if ranks != expected_ranks:
            return VoteValidationResult(
                is_valid=False,
                error_message="Los rankings deben ser consecutivos desde 1"
            )

        # Verificar candidatos únicos
        if len(candidate_ids) != len(set(candidate_ids)):
            return VoteValidationResult(
                is_valid=False,
                error_message="No puede ordenar el mismo candidato múltiples veces"
            )

        # Verificar que todos los candidatos son válidos
        valid_candidates = db_session.query(Candidate).filter(
            Candidate.id.in_(candidate_ids),
            Candidate.election_id == election.id,
            Candidate.is_active == True,
            Candidate.is_disqualified == False
        ).count()

        if valid_candidates != len(candidate_ids):
            return VoteValidationResult(
                is_valid=False,
                error_message="Uno o más candidatos no son válidos"
            )

        return VoteValidationResult(is_valid=True)

    def cast_vote(
        self,
        voter_id: int,
        election_id: int,
        ballot_data: dict,
        db_session: Session,
        polling_station_id: Optional[int] = None
    ) -> VoteResult:
        existing = self._check_existing_vote(voter_id, election_id, db_session)
        if existing:
            return existing

        return self._create_vote(
            voter_id, election_id, ballot_data, db_session, polling_station_id
        )

    def get_ballot_structure(self) -> dict:
        return {
            "type": "ranked_choice",
            "require_full_ranking": self.require_full_ranking,
            "fields": {
                "rankings": {
                    "type": "array[object]",
                    "item_structure": {
                        "candidate_id": "integer",
                        "rank": "integer (1-based)"
                    },
                    "description": "Lista de candidatos con su orden de preferencia"
                }
            }
        }


# Factory para crear métodos de votación
def create_voting_method(election: Election) -> VotingMethod:
    """
    Factory que crea el método de votación apropiado para una elección.

    LSP: Retorna VotingMethod que puede ser cualquier implementación.
    """
    from app.models.election import VotingMethodType

    methods = {
        VotingMethodType.SINGLE: lambda: SingleChoiceVoting(),
        VotingMethodType.MULTIPLE: lambda: MultipleChoiceVoting(
            max_choices=election.max_choices
        ),
        VotingMethodType.RANKED: lambda: RankedChoiceVoting(),
        VotingMethodType.APPROVAL: lambda: MultipleChoiceVoting(
            max_choices=100,  # Sin límite práctico
            min_choices=0
        ),
    }

    method_type = election.voting_method_type
    if method_type not in methods:
        raise ValueError(f"Tipo de votación no soportado: {method_type}")

    return methods[method_type]()
