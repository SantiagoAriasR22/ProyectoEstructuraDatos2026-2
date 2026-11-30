"""Snapshots inmutables del estado de la simulación por instante de tiempo."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EstadoTuberia:
    """Estado hidráulico de una tubería en un instante t."""

    tuberia_id: str
    caudal_m3s: float
    capacidad_max_m3s: float
    utilizacion_pct: float
    exceso_m3s: float = 0.0

    @property
    def en_sobrecarga(self) -> bool:
        return self.utilizacion_pct > 100.0


@dataclass
class EstadoInstante:
    """Foto completa de la red en el minuto t (se almacena en ListaEnlazada)."""

    tiempo_min: int
    intensidad_mm_h: float = 0.0
    estados_tuberias: dict[str, EstadoTuberia] = field(default_factory=dict)
    caudal_descarga_ptar_m3s: float = 0.0
    volumen_almacenado_nodos_m3: dict[str, float] = field(default_factory=dict)
    # Métricas acumuladas para validación de conservación de masa (m³)
    volumen_ingresado_acumulado_m3: float = 0.0
    volumen_en_transito_m3: float = 0.0
    volumen_almacenado_total_m3: float = 0.0
    volumen_descargado_acumulado_m3: float = 0.0
