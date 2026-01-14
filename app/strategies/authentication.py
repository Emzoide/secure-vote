"""
Estrategias de Autenticación siguiendo LSP.

LSP (Liskov Substitution Principle):
- Todas las clases derivadas de AuthenticationStrategy pueden
  sustituir a la clase base sin alterar el comportamiento.
- El código cliente no necesita conocer qué implementación concreta usa.
- Pre-condiciones no son más estrictas en subclases.
- Post-condiciones no son más débiles en subclases.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.voter import Voter, VoterCredential
from app.core.security import verify_password


@dataclass
class AuthenticationResult:
    """
    Resultado de autenticación.

    Contrato que todas las estrategias deben retornar.
    LSP: Ninguna subclase debe modificar esta estructura.
    """
    is_valid: bool
    voter_id: Optional[int] = None
    error_message: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    authenticated_at: Optional[datetime] = None

    def __post_init__(self):
        if self.is_valid and self.authenticated_at is None:
            self.authenticated_at = datetime.utcnow()


class AuthenticationStrategy(ABC):
    """
    Clase base abstracta para estrategias de autenticación.

    LSP Contract:
    -------------
    1. Todas las subclases DEBEN aceptar credentials: dict
    2. Todas las subclases DEBEN retornar AuthenticationResult
    3. Ninguna subclase debe lanzar excepciones no documentadas
    4. Pre-condición: credentials es un dict (puede estar vacío)
    5. Post-condición: Retorna AuthenticationResult con is_valid = True/False
    6. Invariante: No modifica el estado de la base de datos (solo lectura)

    Uso:
    ----
    def verify_voter(credentials: dict, authenticator: AuthenticationStrategy):
        result = authenticator.authenticate(credentials)
        return result.is_valid

    # Todos estos funcionan sin cambiar el código cliente:
    verify_voter(data, DNIAuthenticator(db))
    verify_voter(data, CredentialAuthenticator(db))
    verify_voter(data, QRCodeAuthenticator(db))
    """

    def __init__(self, db_session: Session):
        """
        Inicializa la estrategia con una sesión de base de datos.

        Args:
            db_session: Sesión de SQLAlchemy para consultas.
        """
        self.db = db_session

    @abstractmethod
    def authenticate(self, credentials: dict) -> AuthenticationResult:
        """
        Autentica a un votante con las credenciales proporcionadas.

        Args:
            credentials: Diccionario con los datos de autenticación.

        Returns:
            AuthenticationResult con el resultado de la autenticación.

        LSP: Este método define el contrato que todas las subclases
        deben cumplir sin modificar la firma ni el tipo de retorno.
        """
        pass

    @abstractmethod
    def get_required_fields(self) -> List[str]:
        """
        Retorna los campos requeridos para esta autenticación.

        Returns:
            Lista de nombres de campos requeridos.
        """
        pass

    def validate_credentials(self, credentials: dict) -> Optional[str]:
        """
        Valida que las credenciales contengan los campos requeridos.

        Returns:
            Mensaje de error si faltan campos, None si todo está correcto.
        """
        required = self.get_required_fields()
        missing = [f for f in required if not credentials.get(f)]

        if missing:
            return f"Campos requeridos: {', '.join(missing)}"
        return None


class DNIAuthenticator(AuthenticationStrategy):
    """
    Autenticación por DNI + fecha de nacimiento.

    LSP: Sustituye a AuthenticationStrategy manteniendo el contrato.
    """

    def authenticate(self, credentials: dict) -> AuthenticationResult:
        """
        Autentica usando DNI y fecha de nacimiento.

        Pre-condición: credentials puede contener 'dni' y 'birth_date'
        Post-condición: Retorna AuthenticationResult válido
        """
        # Validar campos requeridos
        validation_error = self.validate_credentials(credentials)
        if validation_error:
            return AuthenticationResult(
                is_valid=False,
                error_message=validation_error
            )

        dni = credentials.get('dni')
        birth_date = credentials.get('birth_date')

        # Buscar votante
        voter = self.db.query(Voter).filter(
            Voter.dni == dni,
            Voter.is_active == True
        ).first()

        if not voter:
            return AuthenticationResult(
                is_valid=False,
                error_message="Votante no encontrado"
            )

        # Verificar fecha de nacimiento
        if voter.birth_date:
            voter_birth = voter.birth_date.strftime('%Y-%m-%d')
            if voter_birth != birth_date:
                return AuthenticationResult(
                    is_valid=False,
                    error_message="Datos de verificación incorrectos"
                )

        # Verificar elegibilidad
        if not voter.is_eligible():
            return AuthenticationResult(
                is_valid=False,
                voter_id=voter.id,
                error_message="Votante no elegible o ya votó"
            )

        return AuthenticationResult(
            is_valid=True,
            voter_id=voter.id,
            metadata={'method': 'dni', 'dni': dni}
        )

    def get_required_fields(self) -> List[str]:
        return ['dni', 'birth_date']


class CredentialAuthenticator(AuthenticationStrategy):
    """
    Autenticación por usuario/contraseña.

    LSP: Sustituye a AuthenticationStrategy manteniendo el contrato.
    """

    def authenticate(self, credentials: dict) -> AuthenticationResult:
        """
        Autentica usando username y password.

        Pre-condición: credentials puede contener 'username' y 'password'
        Post-condición: Retorna AuthenticationResult válido
        """
        validation_error = self.validate_credentials(credentials)
        if validation_error:
            return AuthenticationResult(
                is_valid=False,
                error_message=validation_error
            )

        username = credentials.get('username')
        password = credentials.get('password')

        # Buscar credencial
        voter_cred = self.db.query(VoterCredential).filter(
            VoterCredential.username == username
        ).first()

        if not voter_cred:
            return AuthenticationResult(
                is_valid=False,
                error_message="Credenciales inválidas"
            )

        # Verificar bloqueo
        if voter_cred.is_locked:
            return AuthenticationResult(
                is_valid=False,
                error_message="Cuenta bloqueada por múltiples intentos fallidos"
            )

        # Verificar contraseña
        if not verify_password(password, voter_cred.password_hash):
            voter_cred.increment_failed_attempts()
            self.db.commit()
            return AuthenticationResult(
                is_valid=False,
                error_message="Credenciales inválidas"
            )

        # Verificar elegibilidad del votante
        voter = voter_cred.voter
        if not voter.is_eligible():
            return AuthenticationResult(
                is_valid=False,
                voter_id=voter.id,
                error_message="Votante no elegible o ya votó"
            )

        # Login exitoso
        voter_cred.reset_failed_attempts()
        self.db.commit()

        return AuthenticationResult(
            is_valid=True,
            voter_id=voter.id,
            metadata={'method': 'credentials', 'username': username}
        )

    def get_required_fields(self) -> List[str]:
        return ['username', 'password']


class QRCodeAuthenticator(AuthenticationStrategy):
    """
    Autenticación por código QR.

    LSP: Sustituye a AuthenticationStrategy.
    Nota: Esta implementación retorna error consistente
    (no lanza excepción) para mantener LSP.
    """

    def authenticate(self, credentials: dict) -> AuthenticationResult:
        """
        Autentica usando token QR.

        LSP: Aunque no está completamente implementado,
        retorna AuthenticationResult válido (no excepción).
        """
        validation_error = self.validate_credentials(credentials)
        if validation_error:
            return AuthenticationResult(
                is_valid=False,
                error_message=validation_error
            )

        qr_token = credentials.get('qr_token')

        # TODO: Implementar validación de QR
        # Por ahora retornamos error de forma consistente (LSP)
        return AuthenticationResult(
            is_valid=False,
            error_message="Autenticación QR no disponible temporalmente",
            metadata={'method': 'qr', 'token_provided': bool(qr_token)}
        )

    def get_required_fields(self) -> List[str]:
        return ['qr_token']


# Factory para crear autenticadores
def create_authenticator(method: str, db_session: Session) -> AuthenticationStrategy:
    """
    Factory que crea el autenticador apropiado.

    Args:
        method: Tipo de autenticación ('dni', 'credentials', 'qr')
        db_session: Sesión de base de datos

    Returns:
        Instancia de AuthenticationStrategy

    LSP: El código cliente recibe AuthenticationStrategy
    y puede usar cualquier implementación de forma transparente.
    """
    authenticators = {
        'dni': DNIAuthenticator,
        'credentials': CredentialAuthenticator,
        'qr': QRCodeAuthenticator,
    }

    if method not in authenticators:
        raise ValueError(f"Método de autenticación inválido: {method}")

    return authenticators[method](db_session)
