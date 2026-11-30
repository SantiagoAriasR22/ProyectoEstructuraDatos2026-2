"""Entidad NodoRed: alcantarilla (source), pozo de inspección (manhole) o sumidero (sink)."""

from dataclasses import dataclass
from enum import Enum


class TipoNodo(str, Enum):
    SOURCE = "source"    # Alcantarilla de entrada
    MANHOLE = "manhole"  # Pozo de inspección intermedio
    SINK = "sink"        # Sumidero / descarga (PTAR Punta Canoa)


@dataclass
class NodoRed:
    """Representa un vértice en el grafo de la red de alcantarillado."""

    id: str
    tipo: TipoNodo = TipoNodo.MANHOLE
    x: float | None = None
    y: float | None = None
    area_drenaje_ha: float = 0.0
    coef_escorrentia: float = 0.0

