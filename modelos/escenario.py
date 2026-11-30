"""Entidades para escenarios de precipitación y perfiles temporales de lluvia."""

from dataclasses import dataclass, field


@dataclass
class EscenarioLluvia:
    """Describe un escenario de precipitación suministrado por el docente."""

    id: str
    nombre: str
    descripcion: str = ""
    # Lista de intensidades (mm/h) por intervalo temporal, o intensidad constante
    intensidades_mm_h: list[float] = field(default_factory=list)
    duracion_min: int = 60
    intervalo_min: int = 1

