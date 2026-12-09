"""Snapshots inmutables del estado de la simulación por instante de tiempo."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class EstadoTuberia:
    """Estado hidráulico de una tubería en un instante t.

    Semántica de los caudales:
    - ``caudal_m3s``: caudal realmente transportado (encolado) por la tubería,
      acotado por ``capacidad_max_m3s``. Es la base de ``utilizacion_pct``.
    - ``caudal_demanda_m3s``: caudal instantáneo demandado en este intervalo
      (reparto de la lluvia y de las llegadas de aguas arriba). No incluye el
      volumen embalsado en pasos anteriores.
    - ``exceso_m3s`` / ``deficit_m3s``: diferencia positiva entre la demanda
      instantánea y la capacidad máxima.
    - ``progreso_frente``: fracción [0.0, 1.0] del recorrido que ha avanzado el
      frente de agua (0.0 = tubería vacía; 1.0 = el agua llegó al destino).
    """

    tuberia_id: str
    caudal_m3s: float
    capacidad_max_m3s: float
    utilizacion_pct: float
    caudal_demanda_m3s: float = 0.0
    exceso_m3s: float = 0.0
    progreso_frente: float = 0.0
    # Campos visuales/de tránsito (no intervienen en la física).
    progreso_cola: float = 0.0
    volumen_en_transito_m3: float = 0.0
    utilizacion_transito_pct: float = 0.0

    @property
    def deficit_m3s(self) -> float:
        """Alias de ``exceso_m3s``: caudal demandado que no puede transportarse."""
        return self.exceso_m3s

    @property
    def en_sobrecarga(self) -> bool:
        """True si la demanda instantánea supera la capacidad máxima."""
        return self.exceso_m3s > 0.0


@dataclass
class EstadoInstante:
    """Foto completa de la red en el minuto t (se almacena en ListaEnlazada)."""

    tiempo_min: int
    intensidad_mm_h: float = 0.0
    estados_tuberias: dict[str, EstadoTuberia] = field(default_factory=dict)
    caudal_descarga_ptar_m3s: float = 0.0
    volumen_almacenado_nodos_m3: dict[str, float] = field(default_factory=dict)
    almacenado_por_nodo_m3: dict[str, float] = field(default_factory=dict)
    empozado_por_nodo_m3: dict[str, float] = field(default_factory=dict)
    # Métricas acumuladas para validación de conservación de masa (m³)
    volumen_ingresado_acumulado_m3: float = 0.0
    volumen_en_transito_m3: float = 0.0
    volumen_almacenado_total_m3: float = 0.0
    volumen_empozado_m3: float = 0.0
    volumen_rebosado_m3: float = 0.0
    volumen_descargado_acumulado_m3: float = 0.0
    # Duración efectiva de este paso (min); permite reconstruir la duración
    # simulada aunque el último paso sea parcial. No interviene en la física.
    dt_min: float = 0.0

    @property
    def tiempo_fin_min(self) -> int:
        """Minuto acumulado al completar este intervalo (ej. 55 + 5 -> 60)."""
        if self.dt_min > 0:
            return int(round(self.tiempo_min + self.dt_min))
        return self.tiempo_min
