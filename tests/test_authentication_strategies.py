"""
Pruebas de estrategias de autenticación (LSP).
"""
import pytest
from datetime import datetime

from app.strategies.authentication import (
    AuthenticationStrategy,
    AuthenticationResult,
    DNIAuthenticator,
    CredentialAuthenticator,
    QRCodeAuthenticator,
    create_authenticator
)


class TestAuthenticationResult:
    """Pruebas del resultado de autenticación."""

    def test_valid_result(self):
        """Verifica un resultado válido."""
        result = AuthenticationResult(
            is_valid=True,
            voter_id=1,
            metadata={'method': 'test'}
        )

        assert result.is_valid is True
        assert result.voter_id == 1
        assert result.authenticated_at is not None

    def test_invalid_result(self):
        """Verifica un resultado inválido."""
        result = AuthenticationResult(
            is_valid=False,
            error_message="Error de prueba"
        )

        assert result.is_valid is False
        assert result.voter_id is None
        assert result.error_message == "Error de prueba"


class TestDNIAuthenticator:
    """Pruebas del autenticador por DNI."""

    def test_authenticate_success(self, db_session, sample_voter):
        """Verifica autenticación exitosa por DNI."""
        authenticator = DNIAuthenticator(db_session)

        result = authenticator.authenticate({
            'dni': '12345678',
            'birth_date': '1990-05-15'
        })

        assert result.is_valid is True
        assert result.voter_id == sample_voter.id
        assert result.metadata['method'] == 'dni'

    def test_authenticate_missing_fields(self, db_session):
        """Verifica error cuando faltan campos."""
        authenticator = DNIAuthenticator(db_session)

        result = authenticator.authenticate({'dni': '12345678'})

        assert result.is_valid is False
        assert 'birth_date' in result.error_message

    def test_authenticate_voter_not_found(self, db_session):
        """Verifica error cuando el votante no existe."""
        authenticator = DNIAuthenticator(db_session)

        result = authenticator.authenticate({
            'dni': '99999999',
            'birth_date': '1990-01-01'
        })

        assert result.is_valid is False
        assert 'no encontrado' in result.error_message.lower()

    def test_authenticate_wrong_birth_date(self, db_session, sample_voter):
        """Verifica error con fecha de nacimiento incorrecta."""
        authenticator = DNIAuthenticator(db_session)

        result = authenticator.authenticate({
            'dni': '12345678',
            'birth_date': '1985-01-01'  # Fecha incorrecta
        })

        assert result.is_valid is False

    def test_authenticate_already_voted(self, db_session, sample_voter):
        """Verifica error si el votante ya votó."""
        sample_voter.mark_as_voted()
        db_session.commit()

        authenticator = DNIAuthenticator(db_session)

        result = authenticator.authenticate({
            'dni': '12345678',
            'birth_date': '1990-05-15'
        })

        assert result.is_valid is False
        assert 'no elegible' in result.error_message.lower()

    def test_required_fields(self, db_session):
        """Verifica los campos requeridos."""
        authenticator = DNIAuthenticator(db_session)
        required = authenticator.get_required_fields()

        assert 'dni' in required
        assert 'birth_date' in required


class TestCredentialAuthenticator:
    """Pruebas del autenticador por credenciales."""

    def test_authenticate_success(self, db_session, voter_with_credentials):
        """Verifica autenticación exitosa por credenciales."""
        authenticator = CredentialAuthenticator(db_session)

        result = authenticator.authenticate({
            'username': 'juanperez',
            'password': 'password123'
        })

        assert result.is_valid is True
        assert result.voter_id == voter_with_credentials.id
        assert result.metadata['method'] == 'credentials'

    def test_authenticate_wrong_password(self, db_session, voter_with_credentials):
        """Verifica error con contraseña incorrecta."""
        authenticator = CredentialAuthenticator(db_session)

        result = authenticator.authenticate({
            'username': 'juanperez',
            'password': 'wrongpassword'
        })

        assert result.is_valid is False
        assert 'inválidas' in result.error_message.lower()

    def test_authenticate_user_not_found(self, db_session):
        """Verifica error cuando el usuario no existe."""
        authenticator = CredentialAuthenticator(db_session)

        result = authenticator.authenticate({
            'username': 'noexiste',
            'password': 'password123'
        })

        assert result.is_valid is False

    def test_authenticate_locked_account(self, db_session, voter_with_credentials):
        """Verifica error cuando la cuenta está bloqueada."""
        from app.models.voter import VoterCredential

        cred = db_session.query(VoterCredential).filter(
            VoterCredential.voter_id == voter_with_credentials.id
        ).first()

        # Bloquear cuenta
        for _ in range(5):
            cred.increment_failed_attempts()
        db_session.commit()

        authenticator = CredentialAuthenticator(db_session)

        result = authenticator.authenticate({
            'username': 'juanperez',
            'password': 'password123'
        })

        assert result.is_valid is False
        assert 'bloqueada' in result.error_message.lower()


class TestQRCodeAuthenticator:
    """Pruebas del autenticador por QR."""

    def test_authenticate_not_implemented(self, db_session):
        """Verifica que retorna error consistente (LSP)."""
        authenticator = QRCodeAuthenticator(db_session)

        result = authenticator.authenticate({
            'qr_token': 'some-token'
        })

        # LSP: No lanza excepción, retorna resultado válido
        assert result.is_valid is False
        assert result.error_message is not None

    def test_required_fields(self, db_session):
        """Verifica los campos requeridos."""
        authenticator = QRCodeAuthenticator(db_session)
        required = authenticator.get_required_fields()

        assert 'qr_token' in required


class TestAuthenticatorLSP:
    """Pruebas de LSP para autenticadores."""

    def test_all_authenticators_same_interface(self, db_session):
        """
        Verifica que todos los autenticadores tienen la misma interfaz.

        LSP: Todos deben poder usarse de forma intercambiable.
        """
        authenticators = [
            DNIAuthenticator(db_session),
            CredentialAuthenticator(db_session),
            QRCodeAuthenticator(db_session)
        ]

        for auth in authenticators:
            # Todos implementan la interfaz
            assert hasattr(auth, 'authenticate')
            assert hasattr(auth, 'get_required_fields')
            assert hasattr(auth, 'validate_credentials')

            # Todos retornan AuthenticationResult
            result = auth.authenticate({})
            assert isinstance(result, AuthenticationResult)

            # Todos retornan lista de campos
            fields = auth.get_required_fields()
            assert isinstance(fields, list)

    def test_substitution_in_function(self, db_session, sample_voter):
        """
        Verifica que las implementaciones son intercambiables.

        LSP: Una función que recibe AuthenticationStrategy
        debe funcionar con cualquier implementación.
        """

        def authenticate_voter(
            credentials: dict,
            authenticator: AuthenticationStrategy
        ) -> bool:
            """Función genérica que usa cualquier autenticador."""
            result = authenticator.authenticate(credentials)
            return result.is_valid

        # Funciona con DNI
        dni_auth = DNIAuthenticator(db_session)
        assert authenticate_voter(
            {'dni': '12345678', 'birth_date': '1990-05-15'},
            dni_auth
        ) is True

        # Funciona con Credentials (aunque falle)
        cred_auth = CredentialAuthenticator(db_session)
        assert authenticate_voter(
            {'username': 'noexiste', 'password': 'pass'},
            cred_auth
        ) is False

        # Funciona con QR (aunque no esté implementado)
        qr_auth = QRCodeAuthenticator(db_session)
        assert authenticate_voter(
            {'qr_token': 'token'},
            qr_auth
        ) is False  # No lanza excepción

    def test_factory_creates_correct_type(self, db_session):
        """Verifica que el factory crea el tipo correcto."""
        dni_auth = create_authenticator('dni', db_session)
        assert isinstance(dni_auth, DNIAuthenticator)
        assert isinstance(dni_auth, AuthenticationStrategy)

        cred_auth = create_authenticator('credentials', db_session)
        assert isinstance(cred_auth, CredentialAuthenticator)
        assert isinstance(cred_auth, AuthenticationStrategy)

        qr_auth = create_authenticator('qr', db_session)
        assert isinstance(qr_auth, QRCodeAuthenticator)
        assert isinstance(qr_auth, AuthenticationStrategy)

    def test_factory_invalid_method(self, db_session):
        """Verifica error con método inválido."""
        with pytest.raises(ValueError):
            create_authenticator('invalid', db_session)
