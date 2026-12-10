#modelo de datos para un nodo o vertice de la red de alcantarillado

from dataclasses import dataclass
from enum import Enum


#clasifica el rol hidraulico que cumple cada nodo dentro del grafo
class TipoNodo(str, Enum):
    #alcantarilla fuente por donde ingresa la escorrentia de lluvia a la red
    SOURCE = "source"
    #pozo de inspeccion intermedio donde se conectan, convergen o bifurcan tuberias
    MANHOLE = "manhole"
    #sumidero final de descarga hacia la PTAR Punta Canoa
    SINK = "sink"


#representa un vertice del grafo dirigido con su tipo, posicion opcional y datos de cuenca
@dataclass
class NodoRed:
    #identificador unico del nodo en el excel, por ejemplo 1, K o 31
    id: str
    #tipo del nodo dentro de la red; por defecto se crea como pozo intermedio MANHOLE
    tipo: TipoNodo = TipoNodo.MANHOLE
    #coordenada horizontal opcional para dibujo; si es None el lienzo usa COORDENADAS_ANEXO2
    x: float | None = None
    #coordenada vertical opcional para dibujo; si es None el lienzo usa COORDENADAS_ANEXO2
    y: float | None = None
    #area de drenaje en hectareas asignada al nodo; solo es mayor que cero en nodos SOURCE
    area_drenaje_ha: float = 0.0
    #coeficiente de escorrentia C del metodo racional; solo se usa en nodos SOURCE
    coef_escorrentia: float = 0.0
