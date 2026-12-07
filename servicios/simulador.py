"""Motor de simulación temporal del flujo en la red (RF04–RF06, RF09–RF10).

Supuestos del modelo (actualizados tras la auditoría P0):
- La lluvia se calcula con el método racional Q = 0.00278 * C * I * A y se
  inyecta en los nodos fuente.
- Cada tubería tiene una Cola propia con longitud = pasos de tránsito
  (t_i = L_i / V_i), de modo que el agua nunca llega instantáneamente.
- En cada nodo se separan dos conceptos:
    * demanda instantánea: lluvia + llegadas de aguas arriba en este intervalo;
    * volumen embalsado: excedente de intervalos anteriores que no pudo
      transportarse.
  El embalsado NO se convierte en caudal instantáneo: solo se drena cuando
  queda capacidad remanente en las tuberías de salida.
- El excedente que supera la capacidad finita del pozo se registra como
  "volumen rebosado" (se pierde del sistema controladamente y se contabiliza
  en la conservación de masa).
- ``O_i(t)`` se calcula con el caudal realmente transportado, por lo que queda
  siempre en [0, 100]. La sobrecarga se evalúa con la demanda instantánea.
"""

from __future__ import annotations

import math

from config import CAPACIDAD_ALMACENAMIENTO_POZO_M3, VELOCIDAD_REFERENCIA_M_S
from estructuras.cola import Cola
from estructuras.grafo import GrafoDirigido
from estructuras.lista_enlazada import ListaEnlazada
from estructuras.tabla_hash import TablaHash
from modelos.escenario import EscenarioLluvia
from modelos.estado_simulacion import EstadoInstante, EstadoTuberia
from modelos.nodo_red import NodoRed, TipoNodo
from modelos.tuberia import Tuberia


def calcular_caudal_racional(coef_c: float, intensidad_mm_h: float, area_ha: float) -> float:
    """Método racional (Sección 5.2): Q = 0.00278 * C * I * A (m³/s)."""
    return 0.00278 * coef_c * intensidad_mm_h * area_ha


def calcular_porcentaje_utilizacion(caudal_m3s: float, capacidad_max_m3s: float) -> float:
    """Porcentaje de utilización (Sección 5.5): O_i(t) = (Q_i(t) / Qmax_i) * 100.

    Debe invocarse con el caudal transportado; el llamador acota el resultado a
    [0, 100]. Se mantiene como función pura para poder probar la fórmula.
    """
    if capacidad_max_m3s <= 0:
        raise ValueError("La capacidad máxima de la tubería debe ser mayor a 0.")
    return (caudal_m3s / capacidad_max_m3s) * 100.0


def calcular_pasos_transito(
    longitud_m: float,
    velocidad_ms: float,
    intervalo_min: int,
) -> int:
    """Calcula pasos discretos de tránsito a partir de t_i = L_i / V_i.

    Se usa ``ceil`` (mínimo 1 paso) para que ninguna tubería llegue antes de su
    tiempo físico de recorrido.
    """
    if velocidad_ms <= 0:
        raise ValueError("La velocidad de referencia debe ser mayor a 0.")
    if intervalo_min <= 0:
        raise ValueError("El intervalo temporal debe ser mayor a 0.")
    tiempo_seg = longitud_m / velocidad_ms
    dt_seg = intervalo_min * 60.0
    return max(1, math.ceil(tiempo_seg / dt_seg - 1e-9))


def intensidad_media_perfil(
    perfil: list[float],
    inicio_min: float,
    fin_min: float,
) -> float:
    """Promedio de intensidad del perfil minuto a minuto en [inicio, fin).

    Remuestrea por solape temporal: si el intervalo cae a mitad de un minuto,
    pondera la fracción correspondiente. Fuera del perfil devuelve 0.0.
    """
    if not perfil or fin_min <= inicio_min:
        return 0.0

    n = len(perfil)
    indice_inicio = max(0, int(math.floor(inicio_min)))
    indice_fin = min(n, int(math.ceil(fin_min)))
    if indice_inicio >= indice_fin:
        return 0.0

    acumulado = 0.0
    peso_total = 0.0
    for indice in range(indice_inicio, indice_fin):
        solape = min(fin_min, indice + 1.0) - max(inicio_min, float(indice))
        if solape > 0.0:
            acumulado += perfil[indice] * solape
            peso_total += solape

    if peso_total <= 0.0:
        return 0.0
    return acumulado / peso_total


class SimuladorRed:
    """Ejecuta la simulación discreta del transporte de agua en el grafo dirigido."""

    REGLAS_VALIDAS = ("proporcional_capacidad", "equitativa")

    def __init__(
        self,
        grafo: GrafoDirigido,
        velocidad_referencia_ms: float = VELOCIDAD_REFERENCIA_M_S,
        regla_distribucion: str = "proporcional_capacidad",
        capacidad_almacenamiento_m3: float | None = None,
    ) -> None:
        if regla_distribucion not in self.REGLAS_VALIDAS:
            raise ValueError(f"Regla de distribución inválida: '{regla_distribucion}'.")
        if velocidad_referencia_ms <= 0:
            raise ValueError("La velocidad de referencia debe ser mayor a 0.")

        capacidad = (
            CAPACIDAD_ALMACENAMIENTO_POZO_M3
            if capacidad_almacenamiento_m3 is None
            else float(capacidad_almacenamiento_m3)
        )
        if capacidad <= 0:
            raise ValueError("La capacidad de almacenamiento por pozo debe ser mayor a 0.")

        self.grafo = grafo
        self.velocidad_referencia_ms = velocidad_referencia_ms
        self.regla_distribucion = regla_distribucion
        self.capacidad_almacenamiento_m3 = capacidad
        self.historial: ListaEnlazada[EstadoInstante] = ListaEnlazada()

    def _inicializar_colas_transito(
        self,
        intervalo_min: int,
    ) -> tuple[TablaHash[str, Cola[float]], TablaHash[str, float]]:
        """Crea una Cola de tránsito por cada tubería inicializada en 0.0 m³."""
        colas: TablaHash[str, Cola[float]] = TablaHash()
        volumen_en_cola: TablaHash[str, float] = TablaHash()

        for tuberia in self.grafo.obtener_todas_las_aristas():
            assert isinstance(tuberia, Tuberia)
            vel = tuberia.velocidad_ref_ms if tuberia.velocidad_ref_ms is not None else self.velocidad_referencia_ms
            pasos = calcular_pasos_transito(tuberia.longitud_m, vel, intervalo_min)
            cola_tuberia: Cola[float] = Cola()
            for _ in range(pasos):
                cola_tuberia.encolar(0.0)
            colas.insertar(tuberia.id, cola_tuberia)
            volumen_en_cola.insertar(tuberia.id, 0.0)

        return colas, volumen_en_cola

    def _distribuir_volumen(self, volumen_disponible: float, salientes: list[Tuberia]) -> list[float]:
        """Reparte el volumen instantáneo disponible entre las tuberías salientes."""
        if not salientes or volumen_disponible <= 0.0:
            return [0.0 for _ in salientes]

        if self.regla_distribucion == "equitativa":
            fraccion = 1.0 / len(salientes)
            return [volumen_disponible * fraccion for _ in salientes]

        # Por defecto: proporcional a la capacidad máxima Qmax de cada tubería saliente
        suma_qmax = sum(t.capacidad_max_m3s for t in salientes)
        return [volumen_disponible * (t.capacidad_max_m3s / suma_qmax) for t in salientes]

    def _progreso_frente(self, cola: Cola[float], vol_salido: float) -> float:
        """Fracción del recorrido cubierta por el frente de agua (0.0 a 1.0).

        La Cola de tránsito almacena los volúmenes desde el frente (índice 0,
        el próximo a salir) hasta la entrada (índice N-1, el recién encolado).
        Se recorre con ``como_lista()`` sin modificarla ni vaciarla.
        """
        if vol_salido > 0.0:
            # En este paso el agua alcanzó (o terminó de salir hacia) el destino.
            return 1.0

        volumenes = cola.como_lista()
        n = len(volumenes)
        if n == 0:
            return 0.0

        for indice, volumen in enumerate(volumenes):
            if volumen > 0.0:
                # idx 0 (frente) => 1.0 ; idx N-1 (recién entrado) => 1/N
                return min(1.0, max(0.0, (n - indice) / n))
        return 0.0

    def _intensidad_paso(
        self,
        escenario: EscenarioLluvia,
        inicio_min: float,
        fin_min: float,
        duracion_lluvia_min: int | None = None,
    ) -> float:
        """Intensidad representativa del paso [inicio_min, fin_min).

        Si ``duracion_lluvia_min`` no es None, la lluvia se corta en ese minuto:
        el tramo del intervalo posterior al corte aporta 0 mm/h y el promedio se
        pondera sobre la duración completa del intervalo.
        """
        perfil = escenario.intensidades_mm_h
        if not perfil:
            return 0.0

        fin_lluvia = fin_min
        if duracion_lluvia_min is not None:
            fin_lluvia = min(fin_min, float(duracion_lluvia_min))
            if fin_lluvia <= inicio_min:
                return 0.0

        # Sin corte (o corte posterior al intervalo): comportamiento histórico.
        if fin_lluvia >= fin_min:
            if escenario.es_constante:
                # Un escenario constante se mantiene durante toda la simulación.
                return float(perfil[0])
            return intensidad_media_perfil(perfil, inicio_min, fin_min)

        # Intervalo parcialmente lluvioso: promedio ponderado por el tiempo real.
        fraccion_lluviosa = (fin_lluvia - inicio_min) / (fin_min - inicio_min)
        if escenario.es_constante:
            return float(perfil[0]) * fraccion_lluviosa
        promedio_lluvioso = intensidad_media_perfil(perfil, inicio_min, fin_lluvia)
        return promedio_lluvioso * fraccion_lluviosa

    def ejecutar(
        self,
        escenario: EscenarioLluvia,
        duracion_min: int | None = None,
        intervalo_min: int | None = None,
        duracion_lluvia_min: int | None = None,
    ) -> ListaEnlazada[EstadoInstante]:
        """Ejecuta la simulación completa para un escenario y retorna el historial.

        ``duracion_lluvia_min`` es opcional: si se indica, la lluvia cesa en ese
        minuto y la red sigue drenando pozos y colas hasta el final.
        """
        duracion = duracion_min if duracion_min is not None else escenario.duracion_min
        intervalo = intervalo_min if intervalo_min is not None else escenario.intervalo_min
        if duracion <= 0 or intervalo <= 0:
            raise ValueError("La duración y el intervalo de simulación deben ser positivos.")
        if duracion_lluvia_min is not None and duracion_lluvia_min < 0:
            raise ValueError("La duración de la lluvia no puede ser negativa.")

        num_pasos = max(1, math.ceil(duracion / intervalo))

        # Reinicio limpio para garantizar consistencia/repetibilidad entre ejecuciones
        self.historial = ListaEnlazada()
        colas_transito, vol_en_tuberia = self._inicializar_colas_transito(intervalo)

        nodos_ids = self.grafo.obtener_todos_los_nodos()
        almacenado_nodos: TablaHash[str, float] = TablaHash()
        for nid in nodos_ids:
            almacenado_nodos.insertar(nid, 0.0)

        vol_ingresado_acum = 0.0
        vol_descargado_acum = 0.0
        vol_rebosado_acum = 0.0

        for paso in range(num_pasos):
            tiempo_min = paso * intervalo
            # El último paso puede ser parcial (p. ej. 50 min con intervalo 15).
            dt_min = min(intervalo, duracion - tiempo_min)
            if dt_min <= 0:
                break
            dt_seg = dt_min * 60.0
            # Fraccion del intervalo nominal que dura este paso (1.0 normal; <1.0 en el ultimo paso parcial).
            # Cada posicion de la Cola de transito guarda el volumen de un intervalo COMPLETO, asi que en un
            # paso parcial solo puede salir esa misma fraccion; el resto sigue dentro de la tuberia.
            fraccion_paso = dt_min / intervalo
            intensidad = self._intensidad_paso(
                escenario,
                float(tiempo_min),
                float(tiempo_min + dt_min),
                duracion_lluvia_min=duracion_lluvia_min,
            )

            # Fase 1: Extraer el volumen que llega al final de cada tubería en este paso
            llegadas_por_nodo: TablaHash[str, float] = TablaHash()
            salidas_paso: TablaHash[str, float] = TablaHash()
            for nid in nodos_ids:
                llegadas_por_nodo.insertar(nid, 0.0)

            for tuberia in self.grafo.obtener_todas_las_aristas():
                assert isinstance(tuberia, Tuberia)
                cola_t = colas_transito.obtener(tuberia.id)
                assert cola_t is not None
                vol_frente = cola_t.desencolar()
                # En el paso parcial solo sale la fraccion proporcional al tiempo transcurrido;
                # el resto se queda contabilizado como volumen en transito (no se pierde masa).
                vol_saliente = vol_frente * fraccion_paso
                salidas_paso.insertar(tuberia.id, vol_saliente)

                vol_actual_t = vol_en_tuberia.obtener(tuberia.id) or 0.0
                vol_en_tuberia.insertar(tuberia.id, vol_actual_t - vol_saliente)

                acum_dest = llegadas_por_nodo.obtener(tuberia.destino) or 0.0
                llegadas_por_nodo.insertar(tuberia.destino, acum_dest + vol_saliente)

            # Fase 2: Balance en cada nodo y despacho
            estados_tuberias: dict[str, EstadoTuberia] = {}
            vol_descarga_paso = 0.0
            cap_pozo = self.capacidad_almacenamiento_m3

            for nid in nodos_ids:
                nodo: NodoRed = self.grafo.obtener_nodo(nid)
                vol_lluvia = 0.0
                if nodo.tipo == TipoNodo.SOURCE and nodo.area_drenaje_ha > 0.0 and nodo.coef_escorrentia > 0.0:
                    q_lluvia = calcular_caudal_racional(nodo.coef_escorrentia, intensidad, nodo.area_drenaje_ha)
                    vol_lluvia = q_lluvia * dt_seg
                    vol_ingresado_acum += vol_lluvia

                vol_previo = almacenado_nodos.obtener(nid) or 0.0
                vol_llegado = llegadas_por_nodo.obtener(nid) or 0.0
                # Demanda instantánea: NO incluye el backlog embalsado.
                vol_entrante = vol_llegado + vol_lluvia

                salientes: list[Tuberia] = self.grafo.obtener_aristas_salientes(nid)

                if nodo.tipo == TipoNodo.SINK:
                    # La PTAR recibe todo lo que llega y el volumen almacenado.
                    vol_descarga_paso += vol_previo + vol_entrante
                    vol_descargado_acum += vol_previo + vol_entrante
                    almacenado_nodos.insertar(nid, 0.0)
                    continue

                if not salientes:
                    # Nodo sin salida que no es sumidero: almacena hasta su tope;
                    # lo que no cabe rebosa.
                    total = vol_previo + vol_entrante
                    nuevo = min(total, cap_pozo)
                    vol_rebosado_acum += total - nuevo
                    almacenado_nodos.insertar(nid, nuevo)
                    continue

                demandas = self._distribuir_volumen(vol_entrante, salientes)
                capacidades_vol = [t.capacidad_max_m3s * dt_seg for t in salientes]
                transportado_demanda = [
                    min(vol_dem, cap_vol) for vol_dem, cap_vol in zip(demandas, capacidades_vol)
                ]
                capacidad_remanente = [
                    max(0.0, cap_vol - transportado) for cap_vol, transportado in zip(capacidades_vol, transportado_demanda)
                ]

                # El agua embalsada solo drena si sobra capacidad tras atender
                # la demanda instantánea.
                vol_drenar_total = min(vol_previo, sum(capacidad_remanente))
                suma_remanente = sum(capacidad_remanente)
                if suma_remanente > 0.0 and vol_drenar_total > 0.0:
                    drenajes = [
                        vol_drenar_total * (remanente / suma_remanente) for remanente in capacidad_remanente
                    ]
                else:
                    drenajes = [0.0 for _ in salientes]
                    vol_drenar_total = 0.0

                deficit_total = 0.0
                for tuberia, vol_dem, cap_vol, transportado, drenaje in zip(
                    salientes,
                    demandas,
                    capacidades_vol,
                    transportado_demanda,
                    drenajes,
                ):
                    vol_entra = transportado + drenaje
                    q_transportado = min(vol_entra / dt_seg, tuberia.capacidad_max_m3s)
                    q_demanda = vol_dem / dt_seg
                    utilizacion = min(100.0, calcular_porcentaje_utilizacion(q_transportado, tuberia.capacidad_max_m3s))
                    exceso = max(0.0, q_demanda - tuberia.capacidad_max_m3s)
                    deficit_total += max(0.0, vol_dem - transportado)

                    cola_t = colas_transito.obtener(tuberia.id)
                    assert cola_t is not None
                    cola_t.encolar(vol_entra)

                    vol_actual_t = vol_en_tuberia.obtener(tuberia.id) or 0.0
                    vol_en_tuberia.insertar(tuberia.id, vol_actual_t + vol_entra)

                    estados_tuberias[tuberia.id] = EstadoTuberia(
                        tuberia_id=tuberia.id,
                        caudal_m3s=q_transportado,
                        capacidad_max_m3s=tuberia.capacidad_max_m3s,
                        utilizacion_pct=utilizacion,
                        caudal_demanda_m3s=q_demanda,
                        exceso_m3s=exceso,
                        progreso_frente=self._progreso_frente(
                            cola_t, salidas_paso.obtener(tuberia.id) or 0.0
                        ),
                    )

                # Balance del pozo: lo que no se transportó se embalsa, con tope.
                volumen_nuevo = vol_previo - vol_drenar_total + deficit_total
                if volumen_nuevo < 0.0:
                    volumen_nuevo = 0.0
                rebose = max(0.0, volumen_nuevo - cap_pozo)
                if rebose > 0.0:
                    volumen_nuevo = cap_pozo
                vol_rebosado_acum += rebose
                almacenado_nodos.insertar(nid, volumen_nuevo)

            # Fase 3: Guardar snapshot inmutable en la ListaEnlazada de historial
            vol_transito_total = sum(vol_en_tuberia.valores())
            snapshot_almacenado = {nid: (almacenado_nodos.obtener(nid) or 0.0) for nid in nodos_ids}
            vol_almacenado_total = sum(snapshot_almacenado.values())

            estado_paso = EstadoInstante(
                tiempo_min=tiempo_min,
                intensidad_mm_h=intensidad,
                estados_tuberias=estados_tuberias,
                caudal_descarga_ptar_m3s=vol_descarga_paso / dt_seg,
                volumen_almacenado_nodos_m3=snapshot_almacenado,
                volumen_ingresado_acumulado_m3=vol_ingresado_acum,
                volumen_en_transito_m3=vol_transito_total,
                volumen_almacenado_total_m3=vol_almacenado_total,
                volumen_rebosado_m3=vol_rebosado_acum,
                volumen_descargado_acumulado_m3=vol_descargado_acum,
                dt_min=float(dt_min),
            )
            self.historial.agregar_al_final(estado_paso)

        return self.historial

    def obtener_estado(self, paso_indice: int) -> EstadoInstante:
        """Permite consultar cualquier instante anterior guardado en la ListaEnlazada (RF09)."""
        return self.historial.obtener(paso_indice)

    def verificar_conservacion_masa(self, tolerancia: float = 1e-6) -> tuple[bool, float]:
        """Verifica Ingresado == EnTránsito + Almacenado + Rebosado + Descargado."""
        error_maximo = 0.0
        for estado in self.historial:
            total_sistema = (
                estado.volumen_en_transito_m3
                + estado.volumen_almacenado_total_m3
                + estado.volumen_rebosado_m3
                + estado.volumen_descargado_acumulado_m3
            )
            error = abs(estado.volumen_ingresado_acumulado_m3 - total_sistema)
            if error > error_maximo:
                error_maximo = error
        return (error_maximo <= tolerancia, error_maximo)
