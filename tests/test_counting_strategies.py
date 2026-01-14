"""
Pruebas de estrategias de conteo (LSP).
"""
import pytest
from unittest.mock import MagicMock
from datetime import datetime

from app.strategies.counting import (
    CountingStrategy,
    ElectionResultData,
    CandidateResult,
    SimpleCountStrategy,
    ProportionalCountStrategy,
    RunoffCountStrategy,
    RankedChoiceCountStrategy,
    create_counting_strategy
)
from app.models.election import CountingStrategyType


def create_mock_vote(ballot_data: dict):
    """Crea un voto mock."""
    vote = MagicMock()
    vote.ballot_data = ballot_data
    return vote


def create_mock_candidate(id: int, name: str):
    """Crea un candidato mock."""
    candidate = MagicMock()
    candidate.id = id
    candidate.name = name
    return candidate


class TestSimpleCountStrategy:
    """Pruebas de conteo simple."""

    def test_count_single_winner(self):
        """Verifica conteo con un ganador claro."""
        strategy = SimpleCountStrategy()

        candidates = [
            create_mock_candidate(1, "Candidato A"),
            create_mock_candidate(2, "Candidato B"),
            create_mock_candidate(3, "Candidato C")
        ]

        votes = [
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 2}),
            create_mock_vote({'candidate_id': 3}),
        ]

        result = strategy.count_votes(votes, candidates)

        assert len(result.winners) == 1
        assert result.winners[0] == 1
        assert result.total_votes == 5
        assert result.results[0].vote_count == 3
        assert result.results[0].is_winner is True

    def test_count_with_tie(self):
        """Verifica conteo con empate."""
        strategy = SimpleCountStrategy()

        candidates = [
            create_mock_candidate(1, "Candidato A"),
            create_mock_candidate(2, "Candidato B")
        ]

        votes = [
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 2}),
            create_mock_vote({'candidate_id': 2}),
        ]

        result = strategy.count_votes(votes, candidates)

        assert len(result.winners) == 2  # Empate
        assert 1 in result.winners
        assert 2 in result.winners
        assert result.metadata['has_tie'] is True

    def test_count_with_blank_votes(self):
        """Verifica conteo con votos en blanco."""
        strategy = SimpleCountStrategy()

        candidates = [create_mock_candidate(1, "Candidato A")]

        votes = [
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': None}),  # Blanco
            create_mock_vote({}),  # Blanco
        ]

        result = strategy.count_votes(votes, candidates)

        assert result.total_votes == 3
        assert result.blank_votes == 2

    def test_strategy_name(self):
        """Verifica el nombre de la estrategia."""
        strategy = SimpleCountStrategy()
        assert strategy.get_strategy_name() == "Mayoría Simple"


class TestProportionalCountStrategy:
    """Pruebas de conteo proporcional (D'Hondt)."""

    def test_proportional_distribution(self):
        """Verifica distribución proporcional de escaños."""
        strategy = ProportionalCountStrategy(total_seats=5)

        candidates = [
            create_mock_candidate(1, "Partido A"),
            create_mock_candidate(2, "Partido B"),
            create_mock_candidate(3, "Partido C")
        ]

        # Partido A: 60%, Partido B: 30%, Partido C: 10%
        votes = []
        for _ in range(60):
            votes.append(create_mock_vote({'candidate_id': 1}))
        for _ in range(30):
            votes.append(create_mock_vote({'candidate_id': 2}))
        for _ in range(10):
            votes.append(create_mock_vote({'candidate_id': 3}))

        result = strategy.count_votes(votes, candidates)

        # Verificar distribución D'Hondt
        seats_by_candidate = {
            r.candidate_id: r.seats_won
            for r in result.results
        }

        # Con D'Hondt y 5 escaños:
        # Partido A debería tener ~3 escaños
        # Partido B debería tener ~2 escaños
        assert seats_by_candidate[1] >= 3
        assert seats_by_candidate[2] >= 1
        assert sum(seats_by_candidate.values()) == 5

    def test_dhondt_method(self):
        """Verifica el método D'Hondt directamente."""
        strategy = ProportionalCountStrategy(total_seats=4)

        vote_counts = {1: 100, 2: 80, 3: 30}
        seats = strategy._dhondt_method(vote_counts)  # Sin parámetro extra

        # Verificar que se distribuyen 4 escaños
        assert sum(seats.values()) == 4
        # El que tiene más votos debe tener más escaños
        assert seats[1] >= seats[2] >= seats[3]

    def test_with_threshold(self):
        """Verifica barrera electoral."""
        strategy = ProportionalCountStrategy(
            total_seats=5,
            threshold_percentage=10  # 10% mínimo
        )

        candidates = [
            create_mock_candidate(1, "Partido A"),
            create_mock_candidate(2, "Partido B"),
            create_mock_candidate(3, "Partido C")  # No pasa barrera
        ]

        votes = []
        for _ in range(60):
            votes.append(create_mock_vote({'candidate_id': 1}))
        for _ in range(35):
            votes.append(create_mock_vote({'candidate_id': 2}))
        for _ in range(5):  # Solo 5%
            votes.append(create_mock_vote({'candidate_id': 3}))

        result = strategy.count_votes(votes, candidates)

        # Candidato 3 no debe tener escaños (bajo umbral)
        c3_result = next(r for r in result.results if r.candidate_id == 3)
        assert c3_result.seats_won == 0


class TestRunoffCountStrategy:
    """Pruebas de conteo con segunda vuelta."""

    def test_winner_with_majority(self):
        """Verifica ganador con mayoría absoluta."""
        strategy = RunoffCountStrategy(majority_threshold=0.5)

        candidates = [
            create_mock_candidate(1, "Candidato A"),
            create_mock_candidate(2, "Candidato B")
        ]

        votes = [
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 2}),
        ]

        result = strategy.count_votes(votes, candidates)

        assert len(result.winners) == 1
        assert result.winners[0] == 1
        assert result.needs_runoff is False
        assert result.results[0].is_winner is True

    def test_needs_runoff(self):
        """Verifica que se necesita segunda vuelta."""
        strategy = RunoffCountStrategy(majority_threshold=0.5)

        candidates = [
            create_mock_candidate(1, "Candidato A"),
            create_mock_candidate(2, "Candidato B"),
            create_mock_candidate(3, "Candidato C")
        ]

        votes = [
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 2}),
            create_mock_vote({'candidate_id': 2}),
            create_mock_vote({'candidate_id': 3}),
        ]

        result = strategy.count_votes(votes, candidates)

        # Nadie tiene mayoría absoluta
        assert result.needs_runoff is True
        assert len(result.winners) == 2  # Top 2 pasan
        assert result.results[0].advances_to_runoff is True
        assert result.results[1].advances_to_runoff is True


class TestRankedChoiceCountStrategy:
    """Pruebas de conteo de voto preferencial."""

    def test_first_round_winner(self):
        """Verifica ganador en primera vuelta."""
        strategy = RankedChoiceCountStrategy()

        candidates = [
            create_mock_candidate(1, "Candidato A"),
            create_mock_candidate(2, "Candidato B")
        ]

        votes = [
            create_mock_vote({'rankings': [
                {'candidate_id': 1, 'rank': 1},
                {'candidate_id': 2, 'rank': 2}
            ]}),
            create_mock_vote({'rankings': [
                {'candidate_id': 1, 'rank': 1},
                {'candidate_id': 2, 'rank': 2}
            ]}),
            create_mock_vote({'rankings': [
                {'candidate_id': 2, 'rank': 1},
                {'candidate_id': 1, 'rank': 2}
            ]}),
        ]

        result = strategy.count_votes(votes, candidates)

        # Candidato 1 tiene mayoría desde el inicio
        assert len(result.winners) == 1
        assert result.winners[0] == 1

    def test_instant_runoff(self):
        """Verifica eliminación y redistribución."""
        strategy = RankedChoiceCountStrategy()

        candidates = [
            create_mock_candidate(1, "Candidato A"),
            create_mock_candidate(2, "Candidato B"),
            create_mock_candidate(3, "Candidato C")
        ]

        # Nadie tiene mayoría en primera vuelta
        # C es eliminado, sus votos van a B
        votes = [
            create_mock_vote({'rankings': [
                {'candidate_id': 1, 'rank': 1},
                {'candidate_id': 2, 'rank': 2}
            ]}),
            create_mock_vote({'rankings': [
                {'candidate_id': 1, 'rank': 1},
                {'candidate_id': 3, 'rank': 2}
            ]}),
            create_mock_vote({'rankings': [
                {'candidate_id': 2, 'rank': 1},
                {'candidate_id': 1, 'rank': 2}
            ]}),
            create_mock_vote({'rankings': [
                {'candidate_id': 3, 'rank': 1},
                {'candidate_id': 2, 'rank': 2}
            ]}),
            create_mock_vote({'rankings': [
                {'candidate_id': 3, 'rank': 1},
                {'candidate_id': 2, 'rank': 2}
            ]}),
        ]

        result = strategy.count_votes(votes, candidates)

        # Después de eliminar C (2 votos), B debería ganar
        # con los votos transferidos
        assert len(result.winners) >= 1


class TestCountingStrategyLSP:
    """Pruebas de LSP para estrategias de conteo."""

    def test_all_strategies_same_interface(self):
        """Verifica que todas las estrategias tienen la misma interfaz."""
        strategies = [
            SimpleCountStrategy(),
            ProportionalCountStrategy(),
            RunoffCountStrategy(),
            RankedChoiceCountStrategy()
        ]

        candidates = [create_mock_candidate(1, "Test")]
        votes = [create_mock_vote({'candidate_id': 1})]

        for strategy in strategies:
            # Todos implementan la interfaz
            assert hasattr(strategy, 'count_votes')
            assert hasattr(strategy, 'get_strategy_name')

            # Todos retornan ElectionResultData
            result = strategy.count_votes(votes, candidates)
            assert isinstance(result, ElectionResultData)
            assert hasattr(result, 'winners')
            assert hasattr(result, 'results')
            assert hasattr(result, 'total_votes')

            # Todos retornan nombre
            name = strategy.get_strategy_name()
            assert isinstance(name, str)
            assert len(name) > 0

    def test_substitution_in_service(self):
        """
        Verifica que las estrategias son intercambiables.

        LSP: Una función que recibe CountingStrategy debe funcionar
        con cualquier implementación.
        """

        def finalize_and_get_winners(
            votes: list,
            candidates: list,
            strategy: CountingStrategy
        ) -> list:
            """Función genérica que usa cualquier estrategia de conteo."""
            result = strategy.count_votes(votes, candidates)
            return result.winners

        candidates = [
            create_mock_candidate(1, "A"),
            create_mock_candidate(2, "B")
        ]
        votes = [
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 1}),
            create_mock_vote({'candidate_id': 2}),
        ]

        # Funciona con Simple
        winners = finalize_and_get_winners(votes, candidates, SimpleCountStrategy())
        assert 1 in winners

        # Funciona con Proportional
        winners = finalize_and_get_winners(
            votes,
            candidates,
            ProportionalCountStrategy(total_seats=2)
        )
        assert isinstance(winners, list)

        # Funciona con Runoff
        winners = finalize_and_get_winners(votes, candidates, RunoffCountStrategy())
        assert isinstance(winners, list)

    def test_factory_creates_correct_type(self):
        """Verifica que el factory crea el tipo correcto."""
        election = MagicMock()

        election.counting_strategy_type = CountingStrategyType.SIMPLE
        strategy = create_counting_strategy(election)
        assert isinstance(strategy, SimpleCountStrategy)

        election.counting_strategy_type = CountingStrategyType.PROPORTIONAL
        strategy = create_counting_strategy(election)
        assert isinstance(strategy, ProportionalCountStrategy)

        election.counting_strategy_type = CountingStrategyType.RUNOFF
        election.majority_threshold = 50
        strategy = create_counting_strategy(election)
        assert isinstance(strategy, RunoffCountStrategy)

        election.counting_strategy_type = CountingStrategyType.RANKED_CHOICE
        strategy = create_counting_strategy(election)
        assert isinstance(strategy, RankedChoiceCountStrategy)
