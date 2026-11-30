"""Clasificación de tuberías críticas, comparación de escenarios y reportes (RF10–RF12)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, TypeVar

from config import obtener_color_y_estado
from estructuras.lista_enlazada import ListaEnlazada
from estructuras.tabla_hash import TablaHash
from modelos.escenario import EscenarioLluvia
from modelos.estado_simulacion import EstadoInstante, EstadoTuberia

T = TypeVar("T")


@dataclass
class ResumenTuberiaCritica:
    """Resumen consolidado del comportamiento de una tubería a lo largo de un escenario."""

    tuberia_id: str
    utilizacion_max_pct: float
    caudal_pico_m3s: float
    capacidad_max_m3s: float
    exceso_pico_m3s: float
    minuto_pico: int
    pasos_en_sobrecarga: int
    estado_maximo: str

    @property
    def estuvo_sobrecargada(self) -> bool:
        return self.pasos_en_sobrecarga > 0


@dataclass
class ResumenEscenario:
    """Métricas consolidadas de un escenario completo hasta la PTAR Punta Canoa."""

    escenario_id: str
    nombre_escenario: str
    duracion_min: int
    utilizacion_max_global_pct: float
    tuberia_mas_critica: str
    cantidad_tuberias_sobrecargadas: int
    caudal_pico_ptar_m3s: float
    minuto_pico_ptar: int
    volumen_ingresado_m3: float
    volumen_descargado_ptar_m3: float
    volumen_almacenado_max_m3: float
    tuberias_criticas: list[ResumenTuberiaCritica] = field(default_factory=list)


def _mergesort_desc(items: list[T], clave: Callable[[T], float]) -> list[T]:
    """Implementación propia de MergeSort O(n log n) en orden descendente."""
    if len(items) <= 1:
        return list(items)

    mitad = len(items) // 2
    izquierda = _mergesort_desc(items[:mitad], clave)
    derecha = _mergesort_desc(items[mitad:], clave)

    resultado: list[T] = []
    i = j = 0
    while i < len(izquierda) and j < len(derecha):
        if clave(izquierda[i]) >= clave(derecha[j]):
            resultado.append(izquierda[i])
            i += 1
        else:
            resultado.append(derecha[j])
            j += 1
    resultado.extend(izquierda[i:])
    resultado.extend(derecha[j:])
    return resultado


def identificar_tuberias_criticas(
    estado: EstadoInstante,
    top_n: int | None = 10,
    solo_sobrecargadas: bool = False,
) -> list[EstadoTuberia]:
    """Clasifica tuberías en un instante t de mayor a menor porcentaje de utilización (RF10)."""
    candidatas = list(estado.estados_tuberias.values())
    if solo_sobrecargadas:
        candidatas = [e for e in candidatas if e.en_sobrecarga]

    ordenadas = _mergesort_desc(candidatas, lambda e: e.utilizacion_pct)
    if top_n is not None:
        return ordenadas[:top_n]
    return ordenadas


def analizar_escenario(
    escenario: EscenarioLluvia,
    historial: ListaEnlazada[EstadoInstante],
) -> ResumenEscenario:
    """Consolida métricas globales, tuberías críticas y descarga a PTAR para un escenario."""
    if historial.esta_vacia():
        raise ValueError("El historial de simulación está vacío.")

    acumulado: TablaHash[str, ResumenTuberiaCritica] = TablaHash()
    caudal_pico_ptar = 0.0
    minuto_pico_ptar = 0
    vol_almacenado_max = 0.0
    ultimo_estado: EstadoInstante | None = None

    for estado in historial:
        ultimo_estado = estado
        if estado.caudal_descarga_ptar_m3s > caudal_pico_ptar:
            caudal_pico_ptar = estado.caudal_descarga_ptar_m3s
            minuto_pico_ptar = estado.tiempo_min
        if estado.volumen_almacenado_total_m3 > vol_almacenado_max:
            vol_almacenado_max = estado.volumen_almacenado_total_m3

        for tid, est_t in estado.estados_tuberias.items():
            prev = acumulado.obtener(tid)
            _, nombre_estado = obtener_color_y_estado(est_t.utilizacion_pct)
            if prev is None:
                acumulado.insertar(
                    tid,
                    ResumenTuberiaCritica(
                        tuberia_id=tid,
                        utilizacion_max_pct=est_t.utilizacion_pct,
                        caudal_pico_m3s=est_t.caudal_m3s,
                        capacidad_max_m3s=est_t.capacidad_max_m3s,
                        exceso_pico_m3s=est_t.exceso_m3s,
                        minuto_pico=estado.tiempo_min,
                        pasos_en_sobrecarga=1 if est_t.en_sobrecarga else 0,
                        estado_maximo=nombre_estado,
                    ),
                )
            else:
                if est_t.en_sobrecarga:
                    prev.pasos_en_sobrecarga += 1
                if est_t.utilizacion_pct > prev.utilizacion_max_pct:
                    prev.utilizacion_max_pct = est_t.utilizacion_pct
                    prev.caudal_pico_m3s = est_t.caudal_m3s
                    prev.exceso_pico_m3s = est_t.exceso_m3s
                    prev.minuto_pico = estado.tiempo_min
                    prev.estado_maximo = nombre_estado

    assert ultimo_estado is not None
    criticas_ordenadas = _mergesort_desc(acumulado.valores(), lambda r: r.utilizacion_max_pct)
    sobrecargadas = sum(1 for r in criticas_ordenadas if r.estuvo_sobrecargada)
    mas_critica = criticas_ordenadas[0].tuberia_id if criticas_ordenadas else "N/A"
    util_max_global = criticas_ordenadas[0].utilizacion_max_pct if criticas_ordenadas else 0.0

    return ResumenEscenario(
        escenario_id=escenario.id,
        nombre_escenario=escenario.nombre,
        duracion_min=escenario.duracion_min,
        utilizacion_max_global_pct=util_max_global,
        tuberia_mas_critica=mas_critica,
        cantidad_tuberias_sobrecargadas=sobrecargadas,
        caudal_pico_ptar_m3s=caudal_pico_ptar,
        minuto_pico_ptar=minuto_pico_ptar,
        volumen_ingresado_m3=ultimo_estado.volumen_ingresado_acumulado_m3,
        volumen_descargado_ptar_m3=ultimo_estado.volumen_descargado_acumulado_m3,
        volumen_almacenado_max_m3=vol_almacenado_max,
        tuberias_criticas=criticas_ordenadas,
    )


def comparar_escenarios(resumenes: list[ResumenEscenario]) -> list[ResumenEscenario]:
    """Ordena los escenarios de mayor a menor exigencia hidráulica (RF11)."""
    return _mergesort_desc(
        resumenes,
        lambda r: (r.cantidad_tuberias_sobrecargadas * 1000.0) + r.utilizacion_max_global_pct,
    )


def generar_reporte_escenario(resumen: ResumenEscenario, top_n: int = 10) -> str:
    """Genera un reporte textual detallado de un escenario (RF12)."""
    lineas = [
        f"=== REPORTE DE SIMULACIÓN: {resumen.nombre_escenario} ({resumen.escenario_id}) ===",
        f"Duración analizada: {resumen.duracion_min} min",
        f"Tubería más crítica: {resumen.tuberia_mas_critica} ({resumen.utilizacion_max_global_pct:.2f}%)",
        f"Tuberías con sobrecarga (>100%): {resumen.cantidad_tuberias_sobrecargadas}",
        f"Caudal pico en descarga (PTAR Punta Canoa): {resumen.caudal_pico_ptar_m3s:.4f} m³/s (min {resumen.minuto_pico_ptar})",
        f"Volumen ingresado total: {resumen.volumen_ingresado_m3:.2f} m³",
        f"Volumen descargado en PTAR: {resumen.volumen_descargado_ptar_m3:.2f} m³",
        f"Volumen máximo almacenado en pozos: {resumen.volumen_almacenado_max_m3:.2f} m³",
        "",
        f"Top {min(top_n, len(resumen.tuberias_criticas))} tuberías por utilización máxima:",
        f"{'Tubería':<10} {'Uso Máx (%)':>12} {'Q Pico (m³/s)':>14} {'Qmax (m³/s)':>12} {'Min Pico':>9} {'Pasos >100%':>12}  Estado",
        "-" * 86,
    ]
    for item in resumen.tuberias_criticas[:top_n]:
        lineas.append(
            f"{item.tuberia_id:<10} {item.utilizacion_max_pct:>11.2f}% {item.caudal_pico_m3s:>14.4f} "
            f"{item.capacidad_max_m3s:>12.4f} {item.minuto_pico:>9d} {item.pasos_en_sobrecarga:>12d}  {item.estado_maximo}"
        )
    return "\n".join(lineas)


def generar_reporte_comparativo(resumenes: list[ResumenEscenario]) -> str:
    """Genera una tabla comparativa entre múltiples escenarios de lluvia (RF11, RF12)."""
    ordenados = comparar_escenarios(resumenes)
    lineas = [
        "=== COMPARACIÓN DE ESCENARIOS DE PRECIPITACIÓN ===",
        f"{'Escenario':<24} {'Uso Máx (%)':>12} {'Crítica':>9} {'Sobrecarg.':>11} {'Q Pico PTAR':>13} {'Vol. PTAR (m³)':>15}",
        "-" * 90,
    ]
    for r in ordenados:
        lineas.append(
            f"{r.nombre_escenario:<24} {r.utilizacion_max_global_pct:>11.2f}% {r.tuberia_mas_critica:>9} "
            f"{r.cantidad_tuberias_sobrecargadas:>11d} {r.caudal_pico_ptar_m3s:>13.4f} {r.volumen_descargado_ptar_m3:>15.2f}"
        )
    if ordenados:
        lineas.append("")
        lineas.append(
            f"Escenario de mayor exigencia: {ordenados[0].nombre_escenario} "
            f"({ordenados[0].cantidad_tuberias_sobrecargadas} tuberías sobrecargadas, "
            f"máximo {ordenados[0].utilizacion_max_global_pct:.2f}%)."
        )
    return "\n".join(lineas)


def exportar_reporte_archivo(contenido: str, ruta_destino: Path) -> Path:
    """Guarda el reporte generado en disco (UTF-8) y retorna la ruta."""
    ruta_destino.parent.mkdir(parents=True, exist_ok=True)
    ruta_destino.write_text(contenido, encoding="utf-8")
    return ruta_destino
