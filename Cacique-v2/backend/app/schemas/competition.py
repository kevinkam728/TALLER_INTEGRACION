
from pydantic import BaseModel


class CompetitionSpecialization(BaseModel):
    tipo: str  # "liga" | "copa"
    cantidad_fechas: int | None = None
    formato_texto: str | None = None
    existen_vueltas: bool | None = None


class CompetitionResponse(BaseModel):
    id_competicion: int
    espn_slug: str
    nombre: str
    temporada: int
    pais: str
    logo_url: str | None = None
    especializacion: CompetitionSpecialization | None = None

    class Config:
        from_attributes = True


class CompetitionListResponse(BaseModel):
    competiciones: list[CompetitionResponse]
    total: int