#modelo de datos para los escenarios de precipitacion cargados desde el excel

from dataclasses import dataclass, field


#representa un escenario de lluvia con su perfil de intensidad, duracion e intervalo base
@dataclass
class EscenarioLluvia:
    #identificador corto del escenario, por ejemplo E1, E2 o E5
    id: str
    #nombre descriptivo de la condicion climatica, por ejemplo Moderate rain o Extreme rain
    nombre: str
    #texto opcional con informacion adicional del escenario
    descripcion: str = ""
    #lista de intensidades en mm por hora minuto a minuto; si es_constante es True se mantiene fija
    intensidades_mm_h: list[float] = field(default_factory=list)
    #duracion base sugerida del escenario en minutos
    duracion_min: int = 60
    #intervalo de tiempo base en minutos entre cada paso
    intervalo_min: int = 1
    #indica si la intensidad es constante durante toda la lluvia o si varia minuto a minuto
    es_constante: bool = False
