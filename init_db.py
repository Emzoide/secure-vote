"""
Script para inicializar la base de datos de manera controlada.
"""
import sys
from sqlalchemy import text
from app.core.database import Base, engine
# Importar modelos individualmente para asegurar registro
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
    """Crea todas las tablas en la base de datos."""
    print("🔄 Iniciando creación de base de datos...")
    
    try:
        # Intentar conectar primero
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            print("✅ Conexión a base de datos exitosa")
            
        # Crear tablas 
        print("🔨 Creando esquema de base de datos...")
        Base.metadata.create_all(bind=engine)
        print("✅ Tablas creadas correctamente")
            
    except Exception as e:
        print(f"❌ Error CRÍTICO al inicializar base de datos: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    init_database()
