"""
Rutas de la API de votación.
"""
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.election import Election, ElectionStatus, VotingMethodType, CountingStrategyType
from app.models.candidate import Candidate
from app.models.voter import Voter
from app.models.polling_station import PollingStation
from app.models.electoral_roll import ElectoralRoll
from app.models.vote import Vote
from app.services.voting_service import VotingService
from app.services.election_service import ElectionService
from app.services.results_service import ResultsService
from app.strategies.authentication import create_authenticator
from app.strategies.voting import create_voting_method
from app.strategies.counting import create_counting_strategy

router = APIRouter()


# Schemas
class VoterCreate(BaseModel):
    dni: str
    first_name: str
    last_name: str
    email: Optional[str] = None
    birth_date: Optional[datetime] = None


class ElectionCreate(BaseModel):
    title: str
    description: str = ""
    start_date: datetime
    end_date: datetime
    voting_method: str = "single"
    counting_strategy: str = "simple"


class CandidateCreate(BaseModel):
    name: str
    party: str = ""
    description: str = ""


class VoteRequest(BaseModel):
    voter_dni: str
    birth_date: str
    candidate_id: Optional[int] = None
    candidate_ids: Optional[List[int]] = None


class AuthRequest(BaseModel):
    method: str = "dni"
    dni: str
    birth_date: str


# Endpoints
@router.get("/")
def api_info():
    return {
        "api": "Secure Vote API",
        "version": "1.0.0",
        "lsp_demo": "Sistema que demuestra LSP en autenticación, votación y conteo"
    }


@router.post("/polling-stations")
def create_polling_station(
    name: str,
    code: str,
    address: str,
    district: str,
    city: str,
    province: str,
    db: Session = Depends(get_db)
):
    station = PollingStation(
        name=name, code=code, address=address,
        district=district, city=city, province=province
    )
    db.add(station)
    db.commit()
    db.refresh(station)
    return {"id": station.id, "name": station.name, "code": station.code}


@router.get("/polling-stations")
def list_polling_stations(db: Session = Depends(get_db)):
    stations = db.query(PollingStation).all()
    return [{"id": s.id, "name": s.name, "code": s.code} for s in stations]


@router.post("/voters")
def create_voter(voter: VoterCreate, db: Session = Depends(get_db)):
    new_voter = Voter(
        dni=voter.dni,
        first_name=voter.first_name,
        last_name=voter.last_name,
        email=voter.email,
        birth_date=voter.birth_date
    )
    db.add(new_voter)
    db.commit()
    db.refresh(new_voter)
    return {"id": new_voter.id, "dni": new_voter.dni, "name": new_voter.full_name}


@router.get("/voters")
def list_voters(db: Session = Depends(get_db)):
    voters = db.query(Voter).all()
    return [
        {"id": v.id, "dni": v.dni, "name": v.full_name, "has_voted": v.has_voted}
        for v in voters
    ]


@router.post("/elections")
def create_election(election: ElectionCreate, db: Session = Depends(get_db)):
    service = ElectionService(db)

    voting_method = VotingMethodType(election.voting_method)
    counting_strategy = CountingStrategyType(election.counting_strategy)

    new_election = service.create_election(
        title=election.title,
        description=election.description,
        start_date=election.start_date,
        end_date=election.end_date,
        voting_method=voting_method,
        counting_strategy=counting_strategy
    )

    return {
        "id": new_election.id,
        "title": new_election.title,
        "status": new_election.status.value
    }


@router.get("/elections")
def list_elections(db: Session = Depends(get_db)):
    elections = db.query(Election).all()
    return [
        {
            "id": e.id,
            "title": e.title,
            "status": e.status.value,
            "voting_method": e.voting_method_type.value,
            "counting_strategy": e.counting_strategy_type.value,
            "candidates_count": len(e.candidates)
        }
        for e in elections
    ]


@router.get("/elections/{election_id}")
def get_election(election_id: int, db: Session = Depends(get_db)):
    election = db.query(Election).filter(Election.id == election_id).first()
    if not election:
        raise HTTPException(status_code=404, detail="Elección no encontrada")

    return {
        "id": election.id,
        "title": election.title,
        "description": election.description,
        "status": election.status.value,
        "voting_method": election.voting_method_type.value,
        "counting_strategy": election.counting_strategy_type.value,
        "start_date": election.start_date.isoformat(),
        "end_date": election.end_date.isoformat(),
        "candidates": [
            {"id": c.id, "name": c.name, "party": c.party}
            for c in election.candidates
        ]
    }


@router.post("/elections/{election_id}/candidates")
def add_candidate(election_id: int, candidate: CandidateCreate, db: Session = Depends(get_db)):
    service = ElectionService(db)
    new_candidate = service.add_candidate(
        election_id=election_id,
        name=candidate.name,
        party=candidate.party,
        description=candidate.description
    )
    if not new_candidate:
        raise HTTPException(status_code=400, detail="No se pudo agregar candidato")

    return {"id": new_candidate.id, "name": new_candidate.name}


@router.post("/elections/{election_id}/start")
def start_election(election_id: int, db: Session = Depends(get_db)):
    service = ElectionService(db)
    if service.start_election(election_id):
        return {"message": "Elección iniciada", "status": "active"}
    raise HTTPException(status_code=400, detail="No se pudo iniciar la elección")


@router.post("/elections/{election_id}/close")
def close_election(election_id: int, db: Session = Depends(get_db)):
    service = ElectionService(db)
    if service.close_election(election_id):
        return {"message": "Elección cerrada", "status": "closed"}
    raise HTTPException(status_code=400, detail="No se pudo cerrar la elección")


@router.post("/elections/{election_id}/register-voter/{voter_id}")
def register_voter_in_election(
    election_id: int,
    voter_id: int,
    polling_station_id: int,
    db: Session = Depends(get_db)
):
    service = ElectionService(db)
    entry = service.register_voter_in_roll(
        election_id=election_id,
        voter_id=voter_id,
        polling_station_id=polling_station_id
    )
    if not entry:
        raise HTTPException(status_code=400, detail="No se pudo registrar al votante")

    return {"message": "Votante registrado en el padrón", "id": entry.id}


@router.post("/elections/{election_id}/vote")
def cast_vote(election_id: int, vote: VoteRequest, db: Session = Depends(get_db)):
    """
    Emite un voto usando LSP.

    Este endpoint demuestra LSP:
    - Usa AuthenticationStrategy (DNI, Credentials, QR)
    - Usa VotingMethod (Single, Multiple, Ranked)
    """
    # Autenticar usando estrategia LSP
    auth = create_authenticator('dni', db)
    auth_result = auth.authenticate({
        'dni': vote.voter_dni,
        'birth_date': vote.birth_date
    })

    if not auth_result.is_valid:
        raise HTTPException(status_code=401, detail=auth_result.error_message)

    # Obtener elección
    election = db.query(Election).filter(Election.id == election_id).first()
    if not election:
        raise HTTPException(status_code=404, detail="Elección no encontrada")

    # Preparar ballot según método de votación
    if election.voting_method_type == VotingMethodType.SINGLE:
        ballot_data = {"candidate_id": vote.candidate_id}
    elif election.voting_method_type == VotingMethodType.MULTIPLE:
        ballot_data = {"candidate_ids": vote.candidate_ids or []}
    else:
        ballot_data = {"candidate_id": vote.candidate_id}

    # Usar VotingService con LSP
    voting_service = VotingService(db)
    result = voting_service.submit_vote(
        voter_id=auth_result.voter_id,
        election_id=election_id,
        ballot_data=ballot_data
    )

    if not result.success:
        raise HTTPException(status_code=400, detail=result.error_message)

    return {
        "success": True,
        "verification_code": result.verification_code,
        "message": "Voto registrado exitosamente"
    }


@router.get("/elections/{election_id}/results")
def get_results(election_id: int, db: Session = Depends(get_db)):
    """
    Obtiene resultados usando CountingStrategy (LSP).
    """
    service = ResultsService(db)
    results = service.get_results(election_id)

    if not results:
        raise HTTPException(status_code=404, detail="Resultados no disponibles")

    return results


@router.post("/elections/{election_id}/finalize")
def finalize_election(election_id: int, db: Session = Depends(get_db)):
    """
    Finaliza la elección y cuenta votos usando CountingStrategy (LSP).
    """
    service = ResultsService(db)
    result = service.finalize_election(election_id)

    if not result:
        raise HTTPException(status_code=400, detail="No se pudo finalizar")

    return {
        "message": "Elección finalizada",
        "winners": result.winners,
        "total_votes": result.total_votes,
        "strategy": result.strategy_name
    }


@router.get("/elections/{election_id}/live-count")
def get_live_count(election_id: int, db: Session = Depends(get_db)):
    """
    Obtiene conteo en vivo (sin finalizar).
    """
    service = ResultsService(db)
    return service.get_live_count(election_id)


@router.get("/elections/{election_id}/statistics")
def get_statistics(election_id: int, db: Session = Depends(get_db)):
    service = ElectionService(db)
    return service.get_election_statistics(election_id)


# Demo de LSP
@router.get("/demo/lsp")
def demo_lsp():
    """
    Demuestra cómo funciona LSP en el sistema.
    """
    return {
        "title": "Demostración de LSP en Secure Vote",
        "lsp_explanation": "Liskov Substitution Principle permite que las subclases reemplacen a las clases base sin cambiar el comportamiento del programa.",
        "implementations": {
            "authentication": {
                "base": "AuthenticationStrategy",
                "implementations": ["DNIAuthenticator", "CredentialAuthenticator", "QRCodeAuthenticator"],
                "contract": "authenticate(credentials: dict) -> AuthenticationResult",
                "example": "El sistema puede usar cualquier autenticador sin cambiar el código cliente"
            },
            "voting": {
                "base": "VotingMethod",
                "implementations": ["SingleChoiceVoting", "MultipleChoiceVoting", "RankedChoiceVoting"],
                "contract": "validate_ballot() y cast_vote() retornan los mismos tipos",
                "example": "Una elección puede cambiar su método de votación sin modificar el servicio"
            },
            "counting": {
                "base": "CountingStrategy",
                "implementations": ["SimpleCountStrategy", "ProportionalCountStrategy", "RunoffCountStrategy"],
                "contract": "count_votes() -> ElectionResultData",
                "example": "Los resultados se calculan con diferentes estrategias de forma transparente"
            },
            "table_members": {
                "base": "TableMember",
                "implementations": ["TableMember", "TableAdministrator"],
                "contract": "get_permissions() retorna lista de permisos",
                "example": "TableAdministrator extiende TableMember sin reducir permisos (LSP)"
            }
        }
    }
