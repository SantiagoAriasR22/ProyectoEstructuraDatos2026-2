"""Entidades para escenarios de precipitación y perfiles temporales de lluvia."""

from dataclasses import dataclass, field


@dataclass
class EscenarioLluvia:
    """Describe un escenario de precipitación suministrado por el docente.

    ``intensidades_mm_h`` se interpreta como un perfil **minuto a minuto**:
    el índice i corresponde al minuto i de la tormenta. Para una intensidad
    constante se marca ``es_constante=True`` y basta con un valor (o con la
    lista expandida), que se mantiene durante toda la simulación.
    """

    id: str
    nombre: str
    descripcion: str = ""
    # Perfil de intensidades (mm/h) por minuto, o valor constante si es_constante
    intensidades_mm_h: list[float] = field(default_factory=list)
    duracion_min: int = 60
    intervalo_min: int = 1
    es_constante: bool = False

