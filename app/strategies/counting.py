"""
Estrategias de Conteo siguiendo LSP.

LSP (Liskov Substitution Principle):
- Todas las estrategias de conteo pueden sustituirse entre sí
  donde se use CountingStrategy.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any

from app.models.vote import Vote
from app.models.candidate import Candidate


@dataclass
class CandidateResult:
    """Resultado de un candidato individual."""
    candidate_id: int
    candidate_name: str
    vote_count: int
    percentage: float
    rank: int
    is_winner: bool = False
    seats_won: int = 0
    advances_to_runoff: bool = False
    additional_data: dict = field(default_factory=dict)


@dataclass
class ElectionResultData:
    """
    Resultado completo de una elección.

    LSP: Todas las estrategias de conteo retornan este mismo tipo.
    """
    winners: List[int]  # IDs de candidatos ganadores
    results: List[CandidateResult]  # Resultados por candidato
    total_votes: int
    blank_votes: int
    null_votes: int
    participation_rate: Optional[float] = None
    strategy_name: str = ""
    needs_runoff: bool = False
    metadata: dict = field(default_factory=dict)

    @property
    def winner_ids(self) -> List[int]:
        return self.winners

    def get_winner_names(self) -> List[str]:
        return [r.candidate_name for r in self.results if r.is_winner]


class CountingStrategy(ABC):
    """
    Clase base abstracta para estrategias de conteo.

    LSP Contract:
    -------------
    1. Todas las subclases DEBEN retornar ElectionResultData
    2. El conteo es determinístico (mismos votos = mismo resultado)
    3. Los empates se manejan de forma predecible
    4. El resultado siempre tiene al menos un ganador o indica empate

    Uso con LSP:
    ------------
    def finalize_election(votes: List[Vote], strategy: CountingStrategy):
        result = strategy.count_votes(votes, candidates)
        return result.winners

    # Todos estos funcionan sin cambiar el código:
    finalize_election(votes, SimpleCountStrategy())
    finalize_election(votes, ProportionalCountStrategy(seats=5))
    finalize_election(votes, RunoffCountStrategy(threshold=0.5))
    """

    @abstractmethod
    def count_votes(
        self,
        votes: List[Vote],
        candidates: List[Candidate]
    ) -> ElectionResultData:
        """
        Cuenta votos y determina ganadores.

        Args:
            votes: Lista de votos a contar
            candidates: Lista de candidatos de la elección

        Returns:
            ElectionResultData con resultados completos

        LSP: Pre-condición: votes puede estar vacío, candidates no vacío
             Post-condición: Retorna resultado con winners definidos
        """
        pass

    @abstractmethod
    def get_strategy_name(self) -> str:
        """Retorna el nombre de la estrategia."""
        pass

    def _count_blank_and_null(self, votes: List[Vote]) -> tuple:
        """
        Cuenta votos en blanco y nulos.

        Returns:
            (blank_count, null_count)
        """
        blank = 0
        null = 0

        for vote in votes:
            ballot = vote.ballot_data or {}

            # Voto en blanco
            if not ballot or ballot.get('candidate_id') is None:
                if ballot.get('candidate_ids', []) == []:
                    blank += 1
                    continue

            # Voto nulo (datos inválidos)
            if ballot.get('is_null', False):
                null += 1

        return blank, null


class SimpleCountStrategy(CountingStrategy):
    """
    Conteo simple - mayoría de votos gana.

    El candidato con más votos es el ganador.
    En caso de empate, múltiples ganadores.
    """

    def count_votes(
        self,
        votes: List[Vote],
        candidates: List[Candidate]
    ) -> ElectionResultData:
        vote_counts: Dict[int, int] = {c.id: 0 for c in candidates}

        blank, null = self._count_blank_and_null(votes)
        valid_votes = 0

        # Contar votos
        for vote in votes:
            ballot = vote.ballot_data or {}
            candidate_id = ballot.get('candidate_id')

            if candidate_id and candidate_id in vote_counts:
                vote_counts[candidate_id] += 1
                valid_votes += 1

        total_votes = len(votes)

        # Calcular porcentajes y ordenar
        results = []
        for candidate in candidates:
            count = vote_counts[candidate.id]
            percentage = (count / valid_votes * 100) if valid_votes > 0 else 0

            results.append(CandidateResult(
                candidate_id=candidate.id,
                candidate_name=candidate.name,
                vote_count=count,
                percentage=round(percentage, 2),
                rank=0,  # Se asigna después
                is_winner=False
            ))

        # Ordenar por votos (descendente)
        results.sort(key=lambda r: r.vote_count, reverse=True)

        # Asignar ranks
        for i, result in enumerate(results):
            result.rank = i + 1

        # Determinar ganadores (pueden ser múltiples en empate)
        winners = []
        if results and results[0].vote_count > 0:
            max_votes = results[0].vote_count
            for result in results:
                if result.vote_count == max_votes:
                    result.is_winner = True
                    winners.append(result.candidate_id)
                else:
                    break

        return ElectionResultData(
            winners=winners,
            results=results,
            total_votes=total_votes,
            blank_votes=blank,
            null_votes=null,
            strategy_name=self.get_strategy_name(),
            metadata={
                'valid_votes': valid_votes,
                'has_tie': len(winners) > 1
            }
        )

    def get_strategy_name(self) -> str:
        return "Mayoría Simple"


class ProportionalCountStrategy(CountingStrategy):
    """
    Conteo proporcional usando método D'Hondt.

    Distribuye escaños proporcionalmente según los votos.
    """

    def __init__(self, total_seats: int = 5, threshold_percentage: float = 0):
        self.total_seats = total_seats
        self.threshold_percentage = threshold_percentage  # Barrera electoral

    def count_votes(
        self,
        votes: List[Vote],
        candidates: List[Candidate]
    ) -> ElectionResultData:
        vote_counts: Dict[int, int] = {c.id: 0 for c in candidates}

        blank, null = self._count_blank_and_null(votes)

        # Contar votos (puede ser múltiple choice)
        for vote in votes:
            ballot = vote.ballot_data or {}

            # Soportar single y multiple choice
            candidate_ids = ballot.get('candidate_ids', [])
            if not candidate_ids:
                cid = ballot.get('candidate_id')
                if cid:
                    candidate_ids = [cid]

            for candidate_id in candidate_ids:
                if candidate_id in vote_counts:
                    vote_counts[candidate_id] += 1

        total_votes = sum(vote_counts.values())

        # Aplicar barrera electoral
        qualified = {}
        for cid, count in vote_counts.items():
            percentage = (count / total_votes * 100) if total_votes > 0 else 0
            if percentage >= self.threshold_percentage:
                qualified[cid] = count

        # Método D'Hondt
        seats_won = self._dhondt_method(qualified)

        # Construir resultados
        results = []
        for candidate in candidates:
            count = vote_counts[candidate.id]
            percentage = (count / total_votes * 100) if total_votes > 0 else 0
            seats = seats_won.get(candidate.id, 0)

            results.append(CandidateResult(
                candidate_id=candidate.id,
                candidate_name=candidate.name,
                vote_count=count,
                percentage=round(percentage, 2),
                rank=0,
                is_winner=seats > 0,
                seats_won=seats
            ))

        # Ordenar por escaños, luego por votos
        results.sort(key=lambda r: (r.seats_won, r.vote_count), reverse=True)

        for i, result in enumerate(results):
            result.rank = i + 1

        winners = [r.candidate_id for r in results if r.seats_won > 0]

        return ElectionResultData(
            winners=winners,
            results=results,
            total_votes=len(votes),
            blank_votes=blank,
            null_votes=null,
            strategy_name=self.get_strategy_name(),
            metadata={
                'total_seats': self.total_seats,
                'threshold_percentage': self.threshold_percentage,
                'qualified_candidates': len(qualified)
            }
        )

    def _dhondt_method(self, vote_counts: Dict[int, int]) -> Dict[int, int]:
        """
        Implementa el método D'Hondt para distribución proporcional.
        """
        if not vote_counts:
            return {}

        seats = {cid: 0 for cid in vote_counts.keys()}

        for _ in range(self.total_seats):
            # Calcular cocientes
            quotients = {
                cid: votes / (seats[cid] + 1)
                for cid, votes in vote_counts.items()
            }

            # Asignar escaño al mayor cociente
            winner = max(quotients, key=quotients.get)
            seats[winner] += 1

        return seats

    def get_strategy_name(self) -> str:
        return f"Proporcional D'Hondt ({self.total_seats} escaños)"


class RunoffCountStrategy(CountingStrategy):
    """
    Conteo con segunda vuelta.

    Si ningún candidato obtiene mayoría absoluta,
    los dos primeros pasan a segunda vuelta.
    """

    def __init__(self, majority_threshold: float = 0.5):
        self.majority_threshold = majority_threshold  # 0.5 = 50%

    def count_votes(
        self,
        votes: List[Vote],
        candidates: List[Candidate]
    ) -> ElectionResultData:
        vote_counts: Dict[int, int] = {c.id: 0 for c in candidates}

        blank, null = self._count_blank_and_null(votes)
        valid_votes = 0

        for vote in votes:
            ballot = vote.ballot_data or {}
            candidate_id = ballot.get('candidate_id')

            if candidate_id and candidate_id in vote_counts:
                vote_counts[candidate_id] += 1
                valid_votes += 1

        total_votes = len(votes)

        # Construir resultados
        results = []
        for candidate in candidates:
            count = vote_counts[candidate.id]
            percentage = (count / valid_votes * 100) if valid_votes > 0 else 0

            results.append(CandidateResult(
                candidate_id=candidate.id,
                candidate_name=candidate.name,
                vote_count=count,
                percentage=round(percentage, 2),
                rank=0,
                is_winner=False
            ))

        # Ordenar por votos
        results.sort(key=lambda r: r.vote_count, reverse=True)

        for i, result in enumerate(results):
            result.rank = i + 1

        # Verificar mayoría absoluta
        winners = []
        needs_runoff = False

        if results and valid_votes > 0:
            top_percentage = results[0].vote_count / valid_votes

            if top_percentage >= self.majority_threshold:
                # Hay ganador con mayoría absoluta
                results[0].is_winner = True
                winners = [results[0].candidate_id]
            else:
                # Segunda vuelta necesaria
                needs_runoff = True
                # Los dos primeros avanzan
                for i in range(min(2, len(results))):
                    results[i].advances_to_runoff = True
                    winners.append(results[i].candidate_id)

        return ElectionResultData(
            winners=winners,
            results=results,
            total_votes=total_votes,
            blank_votes=blank,
            null_votes=null,
            strategy_name=self.get_strategy_name(),
            needs_runoff=needs_runoff,
            metadata={
                'majority_threshold': self.majority_threshold * 100,
                'valid_votes': valid_votes,
                'top_percentage': round(
                    results[0].percentage if results else 0, 2
                )
            }
        )

    def get_strategy_name(self) -> str:
        return f"Segunda Vuelta ({int(self.majority_threshold * 100)}%)"


class RankedChoiceCountStrategy(CountingStrategy):
    """
    Conteo de voto preferencial (Instant Runoff).

    Elimina candidatos con menos votos y redistribuye
    hasta que uno tenga mayoría.
    """

    def count_votes(
        self,
        votes: List[Vote],
        candidates: List[Candidate]
    ) -> ElectionResultData:
        blank, null = self._count_blank_and_null(votes)

        # Preparar ballots
        active_ballots = []
        for vote in votes:
            ballot = vote.ballot_data or {}
            rankings = ballot.get('rankings', [])
            if rankings:
                # Ordenar por rank
                sorted_rankings = sorted(rankings, key=lambda r: r.get('rank', 999))
                preferences = [r['candidate_id'] for r in sorted_rankings]
                active_ballots.append(preferences)

        active_candidates = {c.id: c for c in candidates}
        rounds = []
        vote_counts = {c.id: 0 for c in candidates}  # Inicializar

        # Proceso de eliminación
        while True:
            if not active_ballots or not active_candidates:
                break

            # Contar primera preferencia
            vote_counts = {cid: 0 for cid in active_candidates.keys()}

            for ballot in active_ballots:
                # Encontrar primera preferencia activa
                for candidate_id in ballot:
                    if candidate_id in active_candidates:
                        vote_counts[candidate_id] += 1
                        break

            total = sum(vote_counts.values())

            # Verificar mayoría
            for cid, count in vote_counts.items():
                if total > 0 and count / total > 0.5:
                    # Tenemos ganador
                    results = self._build_results(
                        candidates, vote_counts, [cid], rounds
                    )
                    return ElectionResultData(
                        winners=[cid],
                        results=results,
                        total_votes=len(votes),
                        blank_votes=blank,
                        null_votes=null,
                        strategy_name=self.get_strategy_name(),
                        metadata={'rounds': len(rounds) + 1}
                    )

            # Eliminar candidato con menos votos
            if vote_counts:
                min_votes = min(vote_counts.values())
                eliminated = [
                    cid for cid, count in vote_counts.items()
                    if count == min_votes
                ][0]  # Si hay empate, eliminar primero encontrado

                rounds.append({
                    'eliminated': eliminated,
                    'counts': vote_counts.copy()
                })

                del active_candidates[eliminated]

            if len(active_candidates) <= 1:
                break

        # Si queda uno o ninguno
        winners = list(active_candidates.keys())
        results = self._build_results(candidates, vote_counts, winners, rounds)

        return ElectionResultData(
            winners=winners,
            results=results,
            total_votes=len(votes),
            blank_votes=blank,
            null_votes=null,
            strategy_name=self.get_strategy_name(),
            metadata={'rounds': len(rounds)}
        )

    def _build_results(
        self,
        candidates: List[Candidate],
        final_counts: Dict[int, int],
        winners: List[int],
        rounds: List[dict]
    ) -> List[CandidateResult]:
        total = sum(final_counts.values())
        results = []

        for candidate in candidates:
            count = final_counts.get(candidate.id, 0)
            percentage = (count / total * 100) if total > 0 else 0

            results.append(CandidateResult(
                candidate_id=candidate.id,
                candidate_name=candidate.name,
                vote_count=count,
                percentage=round(percentage, 2),
                rank=0,
                is_winner=candidate.id in winners
            ))

        results.sort(key=lambda r: r.vote_count, reverse=True)
        for i, r in enumerate(results):
            r.rank = i + 1

        return results

    def get_strategy_name(self) -> str:
        return "Voto Preferencial (IRV)"


# Factory para crear estrategias de conteo
def create_counting_strategy(election) -> CountingStrategy:
    """
    Factory que crea la estrategia de conteo apropiada.

    LSP: Retorna CountingStrategy que puede ser cualquier implementación.
    """
    from app.models.election import CountingStrategyType

    strategies = {
        CountingStrategyType.SIMPLE: lambda: SimpleCountStrategy(),
        CountingStrategyType.PROPORTIONAL: lambda: ProportionalCountStrategy(
            total_seats=5
        ),
        CountingStrategyType.RUNOFF: lambda: RunoffCountStrategy(
            majority_threshold=election.majority_threshold / 100
            if election.majority_threshold
            else 0.5
        ),
        CountingStrategyType.RANKED_CHOICE: lambda: RankedChoiceCountStrategy(),
    }

    strategy_type = election.counting_strategy_type
    if strategy_type not in strategies:
        raise ValueError(f"Estrategia de conteo no soportada: {strategy_type}")

    return strategies[strategy_type]()
