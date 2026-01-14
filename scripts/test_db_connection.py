"""
Script para probar la conexión a la base de datos PostgreSQL.

Uso:
    python scripts/test_db_connection.py
"""
import sys
import os

# Agregar el directorio raíz al path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.core.database import engine, Base, SessionLocal
from app.core.config import get_settings


def test_connection():
    """Prueba la conexión básica a PostgreSQL."""
    settings = get_settings()
    print(f"Probando conexión a: {settings.DATABASE_URL}")
    print("-" * 50)

    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT version()"))
            version = result.scalar()
            print(f"[OK] Conexión exitosa")
            print(f"[OK] PostgreSQL version: {version}")
            return True
    except Exception as e:
        print(f"[ERROR] No se pudo conectar: {e}")
        return False


def test_create_tables():
    """Prueba la creación de tablas."""
    print("\nProbando creación de tablas...")
    print("-" * 50)

    try:
        # Importar todos los modelos para registrarlos
        from app.models import (
            Voter, VoterCredential, PollingStation,
            ElectoralRoll, TableMember, TableAdministrator,
            Election, Candidate, Vote, ElectionResult, AuditLog
        )

        # Crear tablas
        Base.metadata.create_all(bind=engine)
        print("[OK] Tablas creadas correctamente")

        # Listar tablas creadas
        from sqlalchemy import inspect
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        print(f"[OK] Tablas encontradas: {len(tables)}")
        for table in sorted(tables):
            print(f"     - {table}")

        return True
    except Exception as e:
        print(f"[ERROR] Error creando tablas: {e}")
        return False


def test_crud_operations():
    """Prueba operaciones CRUD básicas."""
    print("\nProbando operaciones CRUD...")
    print("-" * 50)

    from app.models.polling_station import PollingStation
    from app.models.voter import Voter
    from app.models.base import UserRole

    session = SessionLocal()

    try:
        # CREATE - Centro de votación
        station = PollingStation(
            name="Centro de Prueba",
            code="TEST-001",
            address="Calle Test 123",
            district="Test",
            city="Lima",
            province="Lima",
            capacity=100
        )
        session.add(station)
        session.commit()
        print(f"[OK] CREATE: Centro de votación creado (ID: {station.id})")

        # CREATE - Votante
        voter = Voter(
            dni="99999999",
            first_name="Test",
            last_name="User",
            email="test@test.com",
            role=UserRole.VOTER,
            polling_station_id=station.id
        )
        session.add(voter)
        session.commit()
        print(f"[OK] CREATE: Votante creado (ID: {voter.id})")

        # READ
        found_voter = session.query(Voter).filter(Voter.dni == "99999999").first()
        assert found_voter is not None
        assert found_voter.full_name == "Test User"
        print(f"[OK] READ: Votante encontrado: {found_voter.full_name}")

        # UPDATE
        found_voter.first_name = "Updated"
        session.commit()
        print(f"[OK] UPDATE: Nombre actualizado a: {found_voter.first_name}")

        # Verificar LSP - is_eligible
        assert found_voter.is_eligible() is True
        found_voter.mark_as_voted()
        session.commit()
        assert found_voter.is_eligible() is False
        print("[OK] LSP: Método is_eligible funciona correctamente")

        # DELETE
        session.delete(found_voter)
        session.delete(station)
        session.commit()
        print("[OK] DELETE: Registros eliminados")

        return True

    except Exception as e:
        session.rollback()
        print(f"[ERROR] Error en CRUD: {e}")
        return False
    finally:
        session.close()


def test_lsp_hierarchy():
    """Prueba la jerarquía LSP de TableMember -> TableAdministrator."""
    print("\nProbando jerarquía LSP (TableMember -> TableAdministrator)...")
    print("-" * 50)

    from app.models.polling_station import PollingStation
    from app.models.table_member import TableMember, TableAdministrator, TableMemberRole
    from app.models.base import UserRole

    session = SessionLocal()

    try:
        # Crear centro de votación
        station = PollingStation(
            name="Centro LSP Test",
            code="LSP-001",
            address="Calle LSP 123",
            district="Test",
            city="Lima",
            province="Lima"
        )
        session.add(station)
        session.commit()

        # Crear TableMember
        member = TableMember(
            dni="11111111",
            first_name="Miembro",
            last_name="Mesa",
            role=UserRole.TABLE_MEMBER,
            polling_station_id=station.id,
            table_role=TableMemberRole.PRESIDENT,
            is_trained=True
        )
        session.add(member)
        session.commit()
        print(f"[OK] TableMember creado (ID: {member.id})")

        # Crear TableAdministrator
        admin = TableAdministrator(
            dni="22222222",
            first_name="Admin",
            last_name="Mesa",
            polling_station_id=station.id,
            is_trained=True,
            system_access_level=2,
            assigned_tables="1,2,3"
        )
        session.add(admin)
        session.commit()
        print(f"[OK] TableAdministrator creado (ID: {admin.id})")

        # Verificar LSP
        def check_permissions(member: TableMember) -> list:
            """Función que espera TableMember (LSP)."""
            return member.get_permissions()

        # Funciona con TableMember
        member_perms = check_permissions(member)
        print(f"[OK] TableMember permisos: {len(member_perms)}")
        assert "verify_voter" in member_perms

        # Funciona con TableAdministrator (LSP)
        admin_perms = check_permissions(admin)
        print(f"[OK] TableAdministrator permisos: {len(admin_perms)}")
        assert "verify_voter" in admin_perms  # Hereda de TableMember
        assert "manage_tables" in admin_perms  # Propio de Admin

        # El admin tiene MÁS permisos (no menos - LSP)
        assert len(admin_perms) > len(member_perms)
        print("[OK] LSP verificado: Admin tiene todos los permisos de Member + extras")

        # Limpiar
        session.delete(admin)
        session.delete(member)
        session.delete(station)
        session.commit()

        return True

    except Exception as e:
        session.rollback()
        print(f"[ERROR] Error en LSP test: {e}")
        return False
    finally:
        session.close()


def main():
    """Ejecuta todas las pruebas."""
    print("=" * 50)
    print("PRUEBAS DE CONEXIÓN A BASE DE DATOS")
    print("=" * 50)

    results = []

    # Test 1: Conexión
    results.append(("Conexión", test_connection()))

    # Test 2: Crear tablas
    results.append(("Crear Tablas", test_create_tables()))

    # Test 3: CRUD
    results.append(("Operaciones CRUD", test_crud_operations()))

    # Test 4: LSP
    results.append(("Jerarquía LSP", test_lsp_hierarchy()))

    # Resumen
    print("\n" + "=" * 50)
    print("RESUMEN")
    print("=" * 50)

    all_passed = True
    for name, passed in results:
        status = "[PASS]" if passed else "[FAIL]"
        print(f"{status} {name}")
        if not passed:
            all_passed = False

    print("=" * 50)
    if all_passed:
        print("Todas las pruebas pasaron correctamente!")
        return 0
    else:
        print("Algunas pruebas fallaron.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
