#modelo de datos para una tuberia o arista dirigida de la red de alcantarillado

from dataclasses import dataclass


#representa una tuberia entre un pozo origen y un pozo destino con sus parametros geometricos e hidraulicos
@dataclass
class Tuberia:
    #identificador unico de la tuberia en el excel, por ejemplo P1 o P36
    id: str
    #id del nodo o pozo desde donde entra el agua
    origen: str
    #id del nodo o pozo hacia donde sale el agua
    destino: str
    #longitud total del tramo en metros
    longitud_m: float
    #diametro interno de la tuberia en metros
    diametro_m: float
    #pendiente del tramo en m sobre m
    pendiente: float
    #coeficiente de rugosidad n de Manning del material de la tuberia
    rugosidad_manning: float
    #capacidad maxima de conduccion Qmax en metros cubicos por segundo leida del dataset
    capacidad_max_m3s: float
    #velocidad de referencia opcional en metros por segundo; si es None se usa la velocidad por defecto de config
    velocidad_ref_ms: float | None = None
