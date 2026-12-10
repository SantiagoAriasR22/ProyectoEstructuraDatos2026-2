from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, TypeVar

from config import obtener_color_y_estado
from estructuras.lista_enlazada import ListaEnlazada
from estructuras.tabla_hash import TablaHash
from modelos.escenario import EscenarioLluvia
from modelos.estado_simulacion import EstadoInstante, EstadoTuberia

#tipo generico usado por el algoritmo de ordenamiento propio MergeSort
T = TypeVar("T")


#guarda el resumen consolidado de una tuberia a lo largo de todo un escenario
@dataclass
class ResumenTuberiaCritica:

    tuberia_id: str
    utilizacion_max_pct: float
    caudal_pico_m3s: float
    caudal_demanda_pico_m3s: float
    capacidad_max_m3s: float
    exceso_pico_m3s: float
    minuto_pico: int
    pasos_en_sobrecarga: int
    estado_maximo: str

    #indica si la tuberia supero su capacidad maxima en al menos un paso
    @property
    def estuvo_sobrecargada(self) -> bool:
        return self.pasos_en_sobrecarga > 0

    #alias de exceso_pico_m3s para consultar el pico de deficit de la tuberia
    @property
    def deficit_pico_m3s(self) -> float:
        return self.exceso_pico_m3s


#guarda las metricas globales, series temporales para graficas y ranking de criticas de un escenario
@dataclass
class ResumenEscenario:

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
    volumen_rebosado_m3: float
    volumen_empozado_max_m3: float = 0.0
    #series temporales que consume el panel de graficas en Matplotlib
    tiempos_min: list[int] = field(default_factory=list)
    duracion_simulada_min: int = 0
    duracion_lluvia_min: int | None = None
    serie_q_ptar: list[float] = field(default_factory=list)
    serie_rebose_acum: list[float] = field(default_factory=list)
    serie_sobrecargadas: list[int] = field(default_factory=list)
    series_tuberias: dict[str, dict[str, object]] = field(default_factory=dict)
    tuberias_criticas: list[ResumenTuberiaCritica] = field(default_factory=list)


#implementacion propia de MergeSort en orden descendente usando una funcion clave para comparar elementos
def _mergesort_desc(items: list[T], clave: Callable[[T], Any]) -> list[T]:
    #caso base: una lista de 0 o 1 elemento ya esta ordenada
    if len(items) <= 1:
        return list(items)

    #divide la lista en dos mitades y ordena cada mitad recursivamente
    mitad = len(items) // 2
    izquierda = _mergesort_desc(items[:mitad], clave)
    derecha = _mergesort_desc(items[mitad:], clave)

    #mezcla ambas mitades colocando siempre primero el elemento con clave mayor
    resultado: list[T] = []
    i = j = 0
    while i < len(izquierda) and j < len(derecha):
        if clave(izquierda[i]) >= clave(derecha[j]):
            resultado.append(izquierda[i])
            i += 1
        else:
            resultado.append(derecha[j])
            j += 1
    #agrega los elementos restantes de la mitad que no termino
    resultado.extend(izquierda[i:])
    resultado.extend(derecha[j:])
    return resultado


#define el criterio para ordenar tuberias por criticidad: uso porcentual, exceso y relacion demanda sobre capacidad
def _clave_criticidad(estado: EstadoTuberia) -> tuple[float, float, float]:
    #el tercer valor desempata tuberias al 100 por ciento priorizando la que recibe mayor demanda relativa
    relacion = (
        estado.caudal_demanda_m3s / estado.capacidad_max_m3s
        if estado.capacidad_max_m3s > 0
        else 0.0
    )
    return (estado.utilizacion_pct, estado.exceso_m3s, relacion)


#ordena las tuberias de un instante concreto de mayor a menor criticidad usando MergeSort propio
def identificar_tuberias_criticas(
    estado: EstadoInstante,
    top_n: int | None = 10,
    solo_sobrecargadas: bool = False,
) -> list[EstadoTuberia]:
    candidatas = list(estado.estados_tuberias.values())
    #si se pide solo sobrecargadas, filtra unicamente las que tienen demanda mayor a Qmax
    if solo_sobrecargadas:
        candidatas = [e for e in candidatas if e.en_sobrecarga]

    ordenadas = _mergesort_desc(candidatas, _clave_criticidad)
    #si se indico un limite top_n, devuelve solo las primeras posiciones
    if top_n is not None:
        return ordenadas[:top_n]
    return ordenadas


#recorre toda la ListaEnlazada del historial para consolidar metricas, series de graficas y ranking del escenario
def analizar_escenario(
    escenario: EscenarioLluvia,
    historial: ListaEnlazada[EstadoInstante],
    duracion_lluvia_min: int | None = None,
) -> ResumenEscenario:
    if historial.esta_vacia():
        raise ValueError("El historial de simulación está vacío.")

    #tabla hash propia para ir acumulando los picos de cada tuberia en O1
    acumulado: TablaHash[str, ResumenTuberiaCritica] = TablaHash()
    caudal_pico_ptar = 0.0
    minuto_pico_ptar = 0
    vol_almacenado_max = 0.0
    vol_empozado_max = 0.0
    ultimo_estado: EstadoInstante | None = None

    #listas donde se guardan las series temporales para las graficas comparativas
    tiempos_min: list[int] = []
    serie_q_ptar: list[float] = []
    serie_rebose_acum: list[float] = []
    serie_sobrecargadas: list[int] = []
    series_tuberias: dict[str, dict[str, object]] = {}
    duracion_total_min = 0.0

    #recorre cada foto guardada en la ListaEnlazada del historial
    for estado in historial:
        ultimo_estado = estado

        #calcula la duracion real de este paso y actualiza las series globales del escenario
        dt_min = float(getattr(estado, "dt_min", 0.0))
        if dt_min <= 0.0:
            dt_min = float(escenario.intervalo_min)
        duracion_total_min += dt_min
        tiempos_min.append(estado.tiempo_min)
        serie_q_ptar.append(estado.caudal_descarga_ptar_m3s)
        serie_rebose_acum.append(estado.volumen_rebosado_m3)
        sobrecarga_instante = 0

        #actualiza los maximos globales de descarga en PTAR, almacenamiento en pozos y empozado
        if estado.caudal_descarga_ptar_m3s > caudal_pico_ptar:
            caudal_pico_ptar = estado.caudal_descarga_ptar_m3s
            minuto_pico_ptar = estado.tiempo_min
        if estado.volumen_almacenado_total_m3 > vol_almacenado_max:
            vol_almacenado_max = estado.volumen_almacenado_total_m3
        if estado.volumen_empozado_m3 > vol_empozado_max:
            vol_empozado_max = estado.volumen_empozado_m3

        #recorre el estado de cada tuberia en este minuto
        for tid, est_t in estado.estados_tuberias.items():
            if est_t.en_sobrecarga:
                sobrecarga_instante += 1

            #crea el diccionario de series individuales de la tuberia la primera vez que aparece
            serie = series_tuberias.get(tid)
            if serie is None:
                serie = {
                    "q_trans": [],
                    "q_dem": [],
                    "utilizacion": [],
                    "sobrecarga": [],
                    "vol_acum": [],
                    "qmax": est_t.capacidad_max_m3s,
                    "minuto_primera_llegada": None,
                }
                series_tuberias[tid] = serie

            q_trans = serie["q_trans"]
            q_dem = serie["q_dem"]
            utilizacion = serie["utilizacion"]
            sobrecarga = serie["sobrecarga"]
            vol_acum = serie["vol_acum"]
            assert isinstance(q_trans, list) and isinstance(q_dem, list)
            assert isinstance(utilizacion, list) and isinstance(sobrecarga, list)
            assert isinstance(vol_acum, list)

            #agrega los valores de este paso a las series temporales de la tuberia
            q_trans.append(est_t.caudal_m3s)
            q_dem.append(est_t.caudal_demanda_m3s)
            utilizacion.append(est_t.utilizacion_pct)
            sobrecarga.append(est_t.en_sobrecarga)
            #acumula el volumen transportado multiplicando el caudal del paso por su duracion en segundos
            volumen_previo = vol_acum[-1] if vol_acum else 0.0
            vol_acum.append(volumen_previo + est_t.caudal_m3s * dt_min * 60.0)
            #registra el primer minuto en que llego agua a esta tuberia
            if serie["minuto_primera_llegada"] is None and est_t.caudal_m3s > 0.0:
                serie["minuto_primera_llegada"] = estado.tiempo_min

            #actualiza el resumen de picos y pasos en sobrecarga de esta tuberia dentro de la TablaHash
            prev = acumulado.obtener(tid)
            _, nombre_estado = obtener_color_y_estado(est_t.utilizacion_pct, est_t.en_sobrecarga)
            if prev is None:
                acumulado.insertar(
                    tid,
                    ResumenTuberiaCritica(
                        tuberia_id=tid,
                        utilizacion_max_pct=est_t.utilizacion_pct,
                        caudal_pico_m3s=est_t.caudal_m3s,
                        caudal_demanda_pico_m3s=est_t.caudal_demanda_m3s,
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
                if est_t.caudal_demanda_m3s > prev.caudal_demanda_pico_m3s:
                    prev.caudal_demanda_pico_m3s = est_t.caudal_demanda_m3s
                if est_t.exceso_m3s > prev.exceso_pico_m3s:
                    prev.exceso_pico_m3s = est_t.exceso_m3s
                if est_t.utilizacion_pct > prev.utilizacion_max_pct:
                    prev.utilizacion_max_pct = est_t.utilizacion_pct
                    prev.caudal_pico_m3s = est_t.caudal_m3s
                    prev.minuto_pico = estado.tiempo_min
                    prev.estado_maximo = nombre_estado

        #guarda cuantas tuberias estuvieron sobrecargadas en este minuto
        serie_sobrecargadas.append(sobrecarga_instante)

    #ordena todas las tuberias de la mas critica a la menos critica con MergeSort propio
    assert ultimo_estado is not None
    criticas_ordenadas = _mergesort_desc(
        acumulado.valores(),
        lambda r: (r.utilizacion_max_pct, r.exceso_pico_m3s),
    )
    sobrecargadas = sum(1 for r in criticas_ordenadas if r.estuvo_sobrecargada)
    mas_critica = criticas_ordenadas[0].tuberia_id if criticas_ordenadas else "N/A"
    util_max_global = criticas_ordenadas[0].utilizacion_max_pct if criticas_ordenadas else 0.0

    #arma y retorna el ResumenEscenario completo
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
        volumen_rebosado_m3=ultimo_estado.volumen_rebosado_m3,
        volumen_empozado_max_m3=vol_empozado_max,
        tiempos_min=tiempos_min,
        duracion_simulada_min=int(round(duracion_total_min)),
        duracion_lluvia_min=duracion_lluvia_min,
        serie_q_ptar=serie_q_ptar,
        serie_rebose_acum=serie_rebose_acum,
        serie_sobrecargadas=serie_sobrecargadas,
        series_tuberias=series_tuberias,
        tuberias_criticas=criticas_ordenadas,
    )


#ordena una lista de escenarios de mayor a menor exigencia hidraulica usando MergeSort propio
def comparar_escenarios(resumenes: list[ResumenEscenario]) -> list[ResumenEscenario]:
    return _mergesort_desc(
        resumenes,
        lambda r: (
            r.cantidad_tuberias_sobrecargadas,
            r.utilizacion_max_global_pct,
            r.volumen_rebosado_m3,
        ),
    )


#construye el texto formateado del reporte detallado de un solo escenario
def generar_reporte_escenario(resumen: ResumenEscenario, top_n: int = 10) -> str:
    duracion_reportada = resumen.duracion_simulada_min or resumen.duracion_min
    lineas = [
        f"=== REPORTE DE SIMULACIÓN: {resumen.nombre_escenario} ({resumen.escenario_id}) ===",
        f"Duración analizada: {duracion_reportada} min",
        f"Tubería más crítica: {resumen.tuberia_mas_critica} ({resumen.utilizacion_max_global_pct:.2f}%)",
        f"Tuberías con sobrecarga (demanda > Qmax): {resumen.cantidad_tuberias_sobrecargadas}",
        f"Caudal pico en descarga (PTAR Punta Canoa): {resumen.caudal_pico_ptar_m3s:.4f} m³/s (min {resumen.minuto_pico_ptar})",
        f"Volumen ingresado total: {resumen.volumen_ingresado_m3:.2f} m³",
        f"Volumen descargado en PTAR: {resumen.volumen_descargado_ptar_m3:.2f} m³",
        f"Volumen máximo almacenado en pozos: {resumen.volumen_almacenado_max_m3:.2f} m³",
        f"Volumen máximo empozado (retornable): {resumen.volumen_empozado_max_m3:.2f} m³",
        f"Volumen rebosado en pozos: {resumen.volumen_rebosado_m3:.2f} m³",
        "",
        f"Top {min(top_n, len(resumen.tuberias_criticas))} tuberías por utilización máxima:",
        f"{'Tubería':<10} {'Uso Máx (%)':>12} {'Q Trans':>10} {'Q Dem':>10} {'Exceso':>10} {'Qmax':>10} {'Min':>6} {'Pasos sob.':>11}  Estado",
        "-" * 108,
    ]
    #si la lluvia termino antes que la simulacion, inserta una linea informando el tiempo de lluvia
    if (
        resumen.duracion_lluvia_min is not None
        and resumen.duracion_lluvia_min < duracion_reportada
    ):
        lineas.insert(
            2,
            f"Duración de la lluvia: {resumen.duracion_lluvia_min} min "
            f"(el resto de la simulación es drenaje de la red)",
        )
    #agrega una fila por cada tuberia dentro del top solicitado
    for item in resumen.tuberias_criticas[:top_n]:
        lineas.append(
            f"{item.tuberia_id:<10} {item.utilizacion_max_pct:>11.2f}% {item.caudal_pico_m3s:>10.4f} "
            f"{item.caudal_demanda_pico_m3s:>10.4f} {item.exceso_pico_m3s:>10.4f} "
            f"{item.capacidad_max_m3s:>10.4f} {item.minuto_pico:>6d} {item.pasos_en_sobrecarga:>12d}  {item.estado_maximo}"
        )
    return "\n".join(lineas)


#construye una tabla de texto comparando todos los escenarios ordenados por exigencia
def generar_reporte_comparativo(resumenes: list[ResumenEscenario]) -> str:
    ordenados = comparar_escenarios(resumenes)
    lineas = [
        "=== COMPARACIÓN DE ESCENARIOS DE PRECIPITACIÓN ===",
        f"{'Escenario':<24} {'Uso Máx (%)':>12} {'Crítica':>9} {'Sobrecarg.':>11} {'Q Pico PTAR':>13} {'Vol. PTAR (m³)':>15} {'Rebose (m³)':>13}",
        "-" * 104,
    ]
    for r in ordenados:
        lineas.append(
            f"{r.nombre_escenario:<24} {r.utilizacion_max_global_pct:>11.2f}% {r.tuberia_mas_critica:>9} "
            f"{r.cantidad_tuberias_sobrecargadas:>11d} {r.caudal_pico_ptar_m3s:>13.4f} "
            f"{r.volumen_descargado_ptar_m3:>15.2f} {r.volumen_rebosado_m3:>13.2f}"
        )
    #destaca al final cual fue el escenario mas exigente para la red
    if ordenados:
        lineas.append("")
        lineas.append(
            f"Escenario de mayor exigencia: {ordenados[0].nombre_escenario} "
            f"({ordenados[0].cantidad_tuberias_sobrecargadas} tuberías sobrecargadas, "
            f"máximo {ordenados[0].utilizacion_max_global_pct:.2f}%, "
            f"rebose {ordenados[0].volumen_rebosado_m3:.2f} m³)."
        )
    return "\n".join(lineas)


#crea la carpeta destino si no existe, guarda el reporte en formato UTF-8 y retorna la ruta
def exportar_reporte_archivo(contenido: str, ruta_destino: Path) -> Path:
    ruta_destino.parent.mkdir(parents=True, exist_ok=True)
    ruta_destino.write_text(contenido, encoding="utf-8")
    return ruta_destino
