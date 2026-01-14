"""
Pruebas de estrategias de votación (LSP).
"""
import pytest
from datetime import datetime

from app.strategies.voting import (
    VotingMethod,
    VoteValidationResult,
    VoteResult,
    SingleChoiceVoting,
    MultipleChoiceVoting,
    RankedChoiceVoting,
    create_voting_method
)
from app.models.election import VotingMethodType


class TestSingleChoiceVoting:
    """Pruebas de votación de opción única."""

    def test_validate_valid_vote(self, db_session, election_with_candidates):
        """Verifica validación de voto válido."""
        election, candidates = election_with_candidates
        voting = SingleChoiceVoting()

        result = voting.validate_ballot(
            {'candidate_id': candidates[0].id},
            election,
            db_session
        )

        assert result.is_valid is True

    def test_validate_blank_vote(self, db_session, sample_election):
        """Verifica voto en blanco."""
        voting = SingleChoiceVoting()

        result = voting.validate_ballot(
            {'candidate_id': None},
            sample_election,
            db_session
        )

        assert result.is_valid is True
        assert 'blanco' in result.warnings[0].lower()

    def test_validate_invalid_candidate(self, db_session, election_with_candidates):
        """Verifica candidato inválido."""
        election, _ = election_with_candidates
        voting = SingleChoiceVoting()

        result = voting.validate_ballot(
            {'candidate_id': 9999},  # No existe
            election,
            db_session
        )

        assert result.is_valid is False
        assert 'no válido' in result.error_message.lower()

    def test_cast_vote_success(
        self,
        db_session,
        election_with_candidates,
        sample_voter,
        voter_in_roll
    ):
        """Verifica emisión de voto exitosa."""
        election, candidates = election_with_candidates
        voting = SingleChoiceVoting()

        result = voting.cast_vote(
            voter_id=sample_voter.id,
            election_id=election.id,
            ballot_data={'candidate_id': candidates[0].id},
            db_session=db_session
        )

        assert result.success is True
        assert result.vote_id is not None
        assert result.verification_code is not None

    def test_cast_vote_already_voted(
        self,
        db_session,
        election_with_candidates,
        sample_voter,
        voter_in_roll
    ):
        """Verifica error si ya votó."""
        election, candidates = election_with_candidates
        voting = SingleChoiceVoting()

        # Primer voto
        voting.cast_vote(
            voter_id=sample_voter.id,
            election_id=election.id,
            ballot_data={'candidate_id': candidates[0].id},
            db_session=db_session
        )

        # Segundo intento
        result = voting.cast_vote(
            voter_id=sample_voter.id,
            election_id=election.id,
            ballot_data={'candidate_id': candidates[1].id},
            db_session=db_session
        )

        assert result.success is False
        assert 'ya' in result.error_message.lower()

    def test_ballot_structure(self):
        """Verifica la estructura del ballot."""
        voting = SingleChoiceVoting()
        structure = voting.get_ballot_structure()

        assert structure['type'] == 'single_choice'
        assert 'candidate_id' in structure['fields']


class TestMultipleChoiceVoting:
    """Pruebas de votación de opción múltiple."""

    def test_validate_valid_vote(self, db_session, election_with_candidates):
        """Verifica validación de voto válido."""
        election, candidates = election_with_candidates
        voting = MultipleChoiceVoting(max_choices=2)

        result = voting.validate_ballot(
            {'candidate_ids': [candidates[0].id, candidates[1].id]},
            election,
            db_session
        )

        assert result.is_valid is True

    def test_validate_too_many_choices(self, db_session, election_with_candidates):
        """Verifica error con demasiadas opciones."""
        election, candidates = election_with_candidates
        voting = MultipleChoiceVoting(max_choices=2)

        result = voting.validate_ballot(
            {'candidate_ids': [c.id for c in candidates]},  # 3 candidatos
            election,
            db_session
        )

        assert result.is_valid is False
        assert '2' in result.error_message

    def test_validate_duplicate_choices(self, db_session, election_with_candidates):
        """Verifica error con candidatos duplicados."""
        election, candidates = election_with_candidates
        voting = MultipleChoiceVoting(max_choices=3)

        result = voting.validate_ballot(
            {'candidate_ids': [candidates[0].id, candidates[0].id]},
            election,
            db_session
        )

        assert result.is_valid is False
        assert 'mismo' in result.error_message.lower()

    def test_validate_too_few_choices(self, db_session, election_with_candidates):
        """Verifica error con pocas opciones."""
        election, candidates = election_with_candidates
        voting = MultipleChoiceVoting(max_choices=3, min_choices=2)

        result = voting.validate_ballot(
            {'candidate_ids': [candidates[0].id]},  # Solo 1
            election,
            db_session
        )

        assert result.is_valid is False


class TestRankedChoiceVoting:
    """Pruebas de votación por ranking."""

    def test_validate_valid_ranking(self, db_session, election_with_candidates):
        """Verifica ranking válido."""
        election, candidates = election_with_candidates
        voting = RankedChoiceVoting()

        result = voting.validate_ballot(
            {
                'rankings': [
                    {'candidate_id': candidates[0].id, 'rank': 1},
                    {'candidate_id': candidates[1].id, 'rank': 2},
                    {'candidate_id': candidates[2].id, 'rank': 3}
                ]
            },
            election,
            db_session
        )

        assert result.is_valid is True

    def test_validate_non_consecutive_ranks(self, db_session, election_with_candidates):
        """Verifica error con ranks no consecutivos."""
        election, candidates = election_with_candidates
        voting = RankedChoiceVoting()

        result = voting.validate_ballot(
            {
                'rankings': [
                    {'candidate_id': candidates[0].id, 'rank': 1},
                    {'candidate_id': candidates[1].id, 'rank': 3},  # Falta 2
                ]
            },
            election,
            db_session
        )

        assert result.is_valid is False
        assert 'consecutivos' in result.error_message.lower()

    def test_validate_duplicate_candidate_in_ranking(
        self,
        db_session,
        election_with_candidates
    ):
        """Verifica error con candidato duplicado en ranking."""
        election, candidates = election_with_candidates
        voting = RankedChoiceVoting()

        result = voting.validate_ballot(
            {
                'rankings': [
                    {'candidate_id': candidates[0].id, 'rank': 1},
                    {'candidate_id': candidates[0].id, 'rank': 2},  # Duplicado
                ]
            },
            election,
            db_session
        )

        assert result.is_valid is False


class TestVotingMethodLSP:
    """Pruebas de LSP para métodos de votación."""

    def test_all_methods_same_interface(self, db_session, sample_election):
        """Verifica que todos los métodos tienen la misma interfaz."""
        methods = [
            SingleChoiceVoting(),
            MultipleChoiceVoting(),
            RankedChoiceVoting()
        ]

        for method in methods:
            # Todos implementan la interfaz
            assert hasattr(method, 'validate_ballot')
            assert hasattr(method, 'cast_vote')
            assert hasattr(method, 'get_ballot_structure')

            # Todos retornan VoteValidationResult
            result = method.validate_ballot({}, sample_election, db_session)
            assert isinstance(result, VoteValidationResult)

            # Todos retornan estructura
            structure = method.get_ballot_structure()
            assert isinstance(structure, dict)
            assert 'type' in structure
            assert 'fields' in structure

    def test_substitution_in_service(
        self,
        db_session,
        election_with_candidates,
        sample_voter,
        voter_in_roll
    ):
        """
        Verifica que los métodos son intercambiables en un servicio.

        LSP: Una función que recibe VotingMethod debe funcionar
        con cualquier implementación.
        """
        election, candidates = election_with_candidates

        def validate_and_describe(
            ballot: dict,
            method: VotingMethod
        ) -> tuple:
            """Función genérica que usa cualquier método de votación."""
            validation = method.validate_ballot(ballot, election, db_session)
            structure = method.get_ballot_structure()
            return validation.is_valid, structure['type']

        # Funciona con SingleChoice
        is_valid, type_name = validate_and_describe(
            {'candidate_id': candidates[0].id},
            SingleChoiceVoting()
        )
        assert type_name == 'single_choice'

        # Funciona con MultipleChoice
        is_valid, type_name = validate_and_describe(
            {'candidate_ids': [candidates[0].id]},
            MultipleChoiceVoting()
        )
        assert type_name == 'multiple_choice'

        # Funciona con RankedChoice
        is_valid, type_name = validate_and_describe(
            {'rankings': [{'candidate_id': candidates[0].id, 'rank': 1}]},
            RankedChoiceVoting()
        )
        assert type_name == 'ranked_choice'

    def test_factory_creates_correct_type(self, sample_election):
        """Verifica que el factory crea el tipo correcto."""
        sample_election.voting_method_type = VotingMethodType.SINGLE
        method = create_voting_method(sample_election)
        assert isinstance(method, SingleChoiceVoting)

        sample_election.voting_method_type = VotingMethodType.MULTIPLE
        sample_election.max_choices = 3
        method = create_voting_method(sample_election)
        assert isinstance(method, MultipleChoiceVoting)

        sample_election.voting_method_type = VotingMethodType.RANKED
        method = create_voting_method(sample_election)
        assert isinstance(method, RankedChoiceVoting)
