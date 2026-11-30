"""Motor de simulación temporal del flujo en la red (RF04–RF06, RF09–RF10)."""

from __future__ import annotations

from config import VELOCIDAD_REFERENCIA_M_S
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
    """Porcentaje de utilización (Sección 5.5): O_i(t) = (Q_i(t) / Qmax_i) * 100."""
    if capacidad_max_m3s <= 0:
        raise ValueError("La capacidad máxima de la tubería debe ser mayor a 0.")
    return (caudal_m3s / capacidad_max_m3s) * 100.0


def calcular_pasos_transito(
    longitud_m: float,
    velocidad_ms: float,
    intervalo_min: int,
) -> int:
    """Calcula pasos discretos de tránsito a partir de t_i = L_i / V_i (mínimo 1 paso)."""
    if velocidad_ms <= 0:
        raise ValueError("La velocidad de referencia debe ser mayor a 0.")
    if intervalo_min <= 0:
        raise ValueError("El intervalo temporal debe ser mayor a 0.")
    tiempo_seg = longitud_m / velocidad_ms
    dt_seg = intervalo_min * 60.0
    return max(1, round(tiempo_seg / dt_seg))


class SimuladorRed:
    """Ejecuta la simulación discreta del transporte de agua en el grafo dirigido.

    Supuestos explícitos del modelo:
    - Cada tubería usa una Cola propia con longitud = pasos_transito (t_i = L_i / V_i),
      garantizando que el agua nunca llegue instantáneamente al siguiente nodo.
    - En nodos de convergencia se suman todos los volúmenes entrantes + lluvia + almacenado.
    - En nodos con varias tuberías de salida se distribuye según `regla_distribucion`:
      'proporcional_capacidad' (por defecto) o 'equitativa'.
    - Si la demanda supera Qmax de una tubería (O_i(t) > 100%), la tubería transporta Qmax
      y el exceso se acumula temporalmente en el pozo origen (conservación de masa exacta).
    - El historial de cada instante se almacena en una ListaEnlazada propia.
    """

    REGLAS_VALIDAS = ("proporcional_capacidad", "equitativa")

    def __init__(
        self,
        grafo: GrafoDirigido,
        velocidad_referencia_ms: float = VELOCIDAD_REFERENCIA_M_S,
        regla_distribucion: str = "proporcional_capacidad",
    ) -> None:
        if regla_distribucion not in self.REGLAS_VALIDAS:
            raise ValueError(f"Regla de distribución inválida: '{regla_distribucion}'.")
        if velocidad_referencia_ms <= 0:
            raise ValueError("La velocidad de referencia debe ser mayor a 0.")

        self.grafo = grafo
        self.velocidad_referencia_ms = velocidad_referencia_ms
        self.regla_distribucion = regla_distribucion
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
        """Reparte el volumen disponible de un nodo entre sus tuberías salientes."""
        if not salientes or volumen_disponible <= 0.0:
            return [0.0 for _ in salientes]

        if self.regla_distribucion == "equitativa":
            fraccion = 1.0 / len(salientes)
            return [volumen_disponible * fraccion for _ in salientes]

        # Por defecto: proporcional a la capacidad máxima Qmax de cada tubería saliente
        suma_qmax = sum(t.capacidad_max_m3s for t in salientes)
        return [volumen_disponible * (t.capacidad_max_m3s / suma_qmax) for t in salientes]

    def ejecutar(
        self,
        escenario: EscenarioLluvia,
        duracion_min: int | None = None,
        intervalo_min: int | None = None,
    ) -> ListaEnlazada[EstadoInstante]:
        """Ejecuta la simulación completa para un escenario y retorna el historial en ListaEnlazada."""
        duracion = duracion_min if duracion_min is not None else escenario.duracion_min
        intervalo = intervalo_min if intervalo_min is not None else escenario.intervalo_min
        if duracion <= 0 or intervalo <= 0:
            raise ValueError("La duración y el intervalo de simulación deben ser positivos.")

        dt_seg = intervalo * 60.0
        num_pasos = max(1, duracion // intervalo)

        # Reinicio limpio para garantizar consistencia/repetibilidad entre ejecuciones
        self.historial = ListaEnlazada()
        colas_transito, vol_en_tuberia = self._inicializar_colas_transito(intervalo)

        nodos_ids = self.grafo.obtener_todos_los_nodos()
        almacenado_nodos: TablaHash[str, float] = TablaHash()
        for nid in nodos_ids:
            almacenado_nodos.insertar(nid, 0.0)

        vol_ingresado_acum = 0.0
        vol_descargado_acum = 0.0

        for paso in range(num_pasos):
            tiempo_min = paso * intervalo
            intensidad = (
                escenario.intensidades_mm_h[paso]
                if paso < len(escenario.intensidades_mm_h)
                else 0.0
            )

            # Fase 1: Extraer el volumen que llega al final de cada tubería en este paso
            llegadas_por_nodo: TablaHash[str, float] = TablaHash()
            for nid in nodos_ids:
                llegadas_por_nodo.insertar(nid, 0.0)

            for tuberia in self.grafo.obtener_todas_las_aristas():
                assert isinstance(tuberia, Tuberia)
                cola_t = colas_transito.obtener(tuberia.id)
                assert cola_t is not None
                vol_saliente = cola_t.desencolar()

                vol_actual_t = vol_en_tuberia.obtener(tuberia.id) or 0.0
                vol_en_tuberia.insertar(tuberia.id, vol_actual_t - vol_saliente)

                acum_dest = llegadas_por_nodo.obtener(tuberia.destino) or 0.0
                llegadas_por_nodo.insertar(tuberia.destino, acum_dest + vol_saliente)

            # Fase 2: Balance en cada nodo (lluvia + llegadas + almacenado previo) y despacho
            estados_tuberias: dict[str, EstadoTuberia] = {}
            vol_descarga_paso = 0.0

            for nid in nodos_ids:
                nodo: NodoRed = self.grafo.obtener_nodo(nid)
                vol_lluvia = 0.0
                if nodo.tipo == TipoNodo.SOURCE and nodo.area_drenaje_ha > 0.0 and nodo.coef_escorrentia > 0.0:
                    q_lluvia = calcular_caudal_racional(nodo.coef_escorrentia, intensidad, nodo.area_drenaje_ha)
                    vol_lluvia = q_lluvia * dt_seg
                    vol_ingresado_acum += vol_lluvia

                vol_previo = almacenado_nodos.obtener(nid) or 0.0
                vol_llegado = llegadas_por_nodo.obtener(nid) or 0.0
                vol_disponible = vol_previo + vol_llegado + vol_lluvia

                salientes: list[Tuberia] = self.grafo.obtener_aristas_salientes(nid)

                if nodo.tipo == TipoNodo.SINK or not salientes:
                    if nodo.tipo == TipoNodo.SINK:
                        vol_descarga_paso += vol_disponible
                        vol_descargado_acum += vol_disponible
                        almacenado_nodos.insertar(nid, 0.0)
                    else:
                        # Nodo sin salida que no es sumidero: retiene el volumen sin perder masa
                        almacenado_nodos.insertar(nid, vol_disponible)
                    continue

                demandas = self._distribuir_volumen(vol_disponible, salientes)
                exceso_total_nodo = 0.0

                for tuberia, vol_dem in zip(salientes, demandas):
                    q_dem = vol_dem / dt_seg
                    vol_max_paso = tuberia.capacidad_max_m3s * dt_seg
                    utilizacion = calcular_porcentaje_utilizacion(q_dem, tuberia.capacidad_max_m3s)

                    if vol_dem > vol_max_paso:
                        vol_entra = vol_max_paso
                        vol_exceso = vol_dem - vol_max_paso
                    else:
                        vol_entra = vol_dem
                        vol_exceso = 0.0

                    exceso_total_nodo += vol_exceso
                    cola_t = colas_transito.obtener(tuberia.id)
                    assert cola_t is not None
                    cola_t.encolar(vol_entra)

                    vol_actual_t = vol_en_tuberia.obtener(tuberia.id) or 0.0
                    vol_en_tuberia.insertar(tuberia.id, vol_actual_t + vol_entra)

                    estados_tuberias[tuberia.id] = EstadoTuberia(
                        tuberia_id=tuberia.id,
                        caudal_m3s=q_dem,
                        capacidad_max_m3s=tuberia.capacidad_max_m3s,
                        utilizacion_pct=utilizacion,
                        exceso_m3s=vol_exceso / dt_seg,
                    )

                almacenado_nodos.insertar(nid, exceso_total_nodo)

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
                volumen_descargado_acumulado_m3=vol_descargado_acum,
            )
            self.historial.agregar_al_final(estado_paso)

        return self.historial

    def obtener_estado(self, paso_indice: int) -> EstadoInstante:
        """Permite consultar cualquier instante anterior guardado en la ListaEnlazada (RF09)."""
        return self.historial.obtener(paso_indice)

    def verificar_conservacion_masa(self, tolerancia: float = 1e-6) -> tuple[bool, float]:
        """Verifica que en todo paso: Ingresado == EnTránsito + Almacenado + Descargado."""
        error_maximo = 0.0
        for estado in self.historial:
            total_sistema = (
                estado.volumen_en_transito_m3
                + estado.volumen_almacenado_total_m3
                + estado.volumen_descargado_acumulado_m3
            )
            error = abs(estado.volumen_ingresado_acumulado_m3 - total_sistema)
            if error > error_maximo:
                error_maximo = error
        return (error_maximo <= tolerancia, error_maximo)
