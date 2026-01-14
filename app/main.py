"""
Punto de entrada principal de la aplicación Secure Vote.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.core.config import get_settings
from app.core.database import init_db, Base, engine
from app.api.routes import router as api_router

settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    description="Sistema de Votación Electrónica con principios SOLID y LSP",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Incluir rutas de la API
app.include_router(api_router, prefix="/api")


@app.on_event("startup")
async def startup_event():
    """Inicializa la base de datos al iniciar."""
    print("✓ Servidor Secure Vote iniciado correctamente")
    print("✓ API disponible en: http://localhost:8000")
    print("✓ Documentación en: http://localhost:8000/docs")



@app.get("/")
async def root():
    """Endpoint raíz."""
    return {
        "message": "Secure Vote API",
        "version": "1.0.0",
        "docs": "/docs",
        "frontend": "/frontend",
        "lsp_demo": "/api/demo/lsp"
    }


@app.get("/health")
async def health_check():
    """Verifica el estado del servicio."""
    from sqlalchemy import text

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"

    return {
        "status": "healthy",
        "database": db_status
    }


@app.get("/frontend")
async def frontend():
    """Sirve el frontend HTML."""
    return FileResponse("static/index.html")
