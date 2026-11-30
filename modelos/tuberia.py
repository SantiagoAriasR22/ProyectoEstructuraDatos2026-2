"""Entidad Tuberia: arista dirigida con atributos geométricos e hidráulicos."""

from dataclasses import dataclass


@dataclass
class Tuberia:
    """Representa una tubería (arista dirigida) entre dos nodos de la red."""

    id: str
    origen: str
    destino: str
    longitud_m: float
    diametro_m: float
    pendiente: float
    rugosidad_manning: float
    capacidad_max_m3s: float
    velocidad_ref_ms: float | None = None

