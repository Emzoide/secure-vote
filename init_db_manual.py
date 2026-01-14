"""
Script para inicializar la base de datos creando tablas UNA POR UNA en orden.
"""
from app.core.database import Base, engine
# Importar modelos para que se registren en metadata
from app.models.polling_station import PollingStation
from app.models.election import Election
from app.models.candidate import Candidate
from app.models.voter import Voter, VoterCredential
from app.models.table_member import TableMember
from app.models.electoral_roll import ElectoralRoll
from app.models.vote import Vote
from app.models.election_result import ElectionResult
from app.models.audit_log import AuditLog

def init_database():
    print("🔨 Creando tablas secuencialmente...")
    
    # Orden específico de creación para evitar problemas de FK
    tables_order = [
        'polling_stations',
        'elections',
        'candidates',
        'voters',
        'voter_credentials',
        'table_members',
        'electoral_rolls',
        'votes',
        'election_results',
        'audit_logs'
    ]
    
    for table_name in tables_order:
        try:
            if table_name in Base.metadata.tables:
                print(f"Creating {table_name}...")
                Base.metadata.tables[table_name].create(bind=engine)
                print(f"✅ {table_name} OK")
        except Exception as e:
            # Si ya existe, ignorar error de "relation already exists"
            if "already exists" in str(e):
                print(f"⚠️ {table_name} ya existe")
            else:
                print(f"❌ Error creando {table_name}: {e}")
                # No salimos, intentamos seguir

if __name__ == "__main__":
    init_database()
