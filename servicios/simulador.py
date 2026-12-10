from __future__ import annotations

import math

from config import (
    CAPACIDAD_ALMACENAMIENTO_POZO_M3,
    CAPACIDAD_EMPOZADO_FUENTE_M3,
    CAPACIDAD_EMPOZADO_INSPECCION_M3,
    CAPACIDAD_POZO_FUENTE_M3,
    CAPACIDAD_POZO_INSPECCION_M3,
    FRACCION_REBOSE_RETORNABLE,
    VELOCIDAD_REFERENCIA_M_S,
)
from estructuras.cola import Cola
from estructuras.grafo import GrafoDirigido
from estructuras.lista_enlazada import ListaEnlazada
from estructuras.tabla_hash import TablaHash
from modelos.escenario import EscenarioLluvia
from modelos.estado_simulacion import EstadoInstante, EstadoTuberia
from modelos.nodo_red import NodoRed, TipoNodo
from modelos.tuberia import Tuberia

#tolerancia minima para decidir si una posicion de la Cola tiene agua
EPS_TRANSITO = 1e-9


#calcula el caudal de lluvia con el metodo racional Q = 0.00278 * C * I * A en m3/s
def calcular_caudal_racional(coef_c: float, intensidad_mm_h: float, area_ha: float) -> float:
    return 0.00278 * coef_c * intensidad_mm_h * area_ha


#calcula el porcentaje de uso de la capacidad de una tuberia respecto a su Qmax
def calcular_porcentaje_utilizacion(caudal_m3s: float, capacidad_max_m3s: float) -> float:
    if capacidad_max_m3s <= 0:
        raise ValueError("La capacidad máxima de la tubería debe ser mayor a 0.")
    return (caudal_m3s / capacidad_max_m3s) * 100.0


#calcula cuantos pasos discretos tarda el agua en recorrer una tuberia segun t = L / V
def calcular_pasos_transito(
    longitud_m: float,
    velocidad_ms: float,
    intervalo_min: int,
) -> int:
    if velocidad_ms <= 0:
        raise ValueError("La velocidad de referencia debe ser mayor a 0.")
    if intervalo_min <= 0:
        raise ValueError("El intervalo temporal debe ser mayor a 0.")
    #convierte el recorrido a segundos y redondea hacia arriba con minimo 1 paso
    tiempo_seg = longitud_m / velocidad_ms
    dt_seg = intervalo_min * 60.0
    return max(1, math.ceil(tiempo_seg / dt_seg - 1e-9))


#calcula la intensidad promedio de un perfil variable de lluvia entre inicio_min y fin_min
def intensidad_media_perfil(
    perfil: list[float],
    inicio_min: float,
    fin_min: float,
) -> float:
    if not perfil or fin_min <= inicio_min:
        return 0.0

    #determina el rango de minutos del perfil que se solapan con el intervalo pedido
    n = len(perfil)
    indice_inicio = max(0, int(math.floor(inicio_min)))
    indice_fin = min(n, int(math.ceil(fin_min)))
    if indice_inicio >= indice_fin:
        return 0.0

    #pondera cada minuto del perfil segun la fraccion de tiempo que cae dentro del intervalo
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


#motor que ejecuta la simulacion temporal discreta del flujo en el grafo dirigido
class SimuladorRed:

    #reglas permitidas para repartir agua cuando un nodo tiene varias tuberias salientes
    REGLAS_VALIDAS = ("proporcional_capacidad", "equitativa")

    #inicializa el simulador validando la regla de distribucion, velocidad y capacidad de pozo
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

        #si no se indica una capacidad fija, usa el valor general definido en config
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
        #si se pasa capacidad_almacenamiento_m3 manualmente, se aplica a todos los nodos y se desactiva el empozado
        self._capacidad_pozo_override = capacidad_almacenamiento_m3
        self.capacidad_almacenamiento_m3 = capacidad
        #lista enlazada propia donde se guarda el historial de estados minuto a minuto
        self.historial: ListaEnlazada[EstadoInstante] = ListaEnlazada()

    #devuelve el tope del recipiente 1 segun si el nodo es fuente o pozo de inspeccion
    def _capacidad_pozo(self, nodo: NodoRed) -> float:
        if self._capacidad_pozo_override is not None:
            return self.capacidad_almacenamiento_m3
        if nodo.tipo == TipoNodo.SOURCE:
            return CAPACIDAD_POZO_FUENTE_M3
        return CAPACIDAD_POZO_INSPECCION_M3

    #devuelve el tope del recipiente 2 de empozado retornable en calle segun el tipo de nodo
    def _capacidad_empozado(self, nodo: NodoRed) -> float:
        if self._capacidad_pozo_override is not None:
            return 0.0
        if nodo.tipo == TipoNodo.SOURCE:
            return CAPACIDAD_EMPOZADO_FUENTE_M3
        return CAPACIDAD_EMPOZADO_INSPECCION_M3

    #crea una Cola FIFO vacia por cada tuberia con tantas posiciones como pasos tarde el agua en cruzarla
    def _inicializar_colas_transito(
        self,
        intervalo_min: int,
    ) -> tuple[TablaHash[str, Cola[float]], TablaHash[str, float]]:
        colas: TablaHash[str, Cola[float]] = TablaHash()
        volumen_en_cola: TablaHash[str, float] = TablaHash()

        for tuberia in self.grafo.obtener_todas_las_aristas():
            assert isinstance(tuberia, Tuberia)
            #usa la velocidad propia de la tuberia si existe, o la velocidad general de referencia
            vel = tuberia.velocidad_ref_ms if tuberia.velocidad_ref_ms is not None else self.velocidad_referencia_ms
            pasos = calcular_pasos_transito(tuberia.longitud_m, vel, intervalo_min)
            #llena la cola inicial con ceros porque al principio todas las tuberias estan secas
            cola_tuberia: Cola[float] = Cola()
            for _ in range(pasos):
                cola_tuberia.encolar(0.0)
            colas.insertar(tuberia.id, cola_tuberia)
            volumen_en_cola.insertar(tuberia.id, 0.0)

        return colas, volumen_en_cola

    #reparte el volumen entrante de un nodo entre sus tuberias salientes segun la regla elegida
    def _distribuir_volumen(self, volumen_disponible: float, salientes: list[Tuberia]) -> list[float]:
        if not salientes or volumen_disponible <= 0.0:
            return [0.0 for _ in salientes]

        #en modo equitativa divide el agua en partes iguales
        if self.regla_distribucion == "equitativa":
            fraccion = 1.0 / len(salientes)
            return [volumen_disponible * fraccion for _ in salientes]

        #por defecto reparte proporcionalmente al Qmax de cada tuberia saliente
        suma_qmax = sum(t.capacidad_max_m3s for t in salientes)
        return [volumen_disponible * (t.capacidad_max_m3s / suma_qmax) for t in salientes]

    #calcula que fraccion del tubo ha recorrido el frente de agua entre 0 y 1 leyendo la Cola sin vaciarla
    def _progreso_frente(self, cola: Cola[float], vol_salido: float) -> float:
        #si en este paso salio agua por el extremo final, el frente ya llego al 100 por ciento
        if vol_salido > 0.0:
            return 1.0

        volumenes = cola.como_lista()
        n = len(volumenes)
        if n == 0:
            return 0.0

        #busca la posicion mas cercana a la salida que contiene agua
        for indice, volumen in enumerate(volumenes):
            if volumen > 0.0:
                return min(1.0, max(0.0, (n - indice) / n))
        return 0.0

    #calcula datos visuales del bloque de agua en transito sin alterar la Cola ni la fisica
    def _datos_transito(
        self,
        cola: Cola[float],
        vol_salido: float,
        capacidad_max_m3s: float,
        intervalo_min: int,
    ) -> tuple[float, float, float, float]:
        valores = cola.como_lista()
        n = len(valores)
        #identifica las posiciones de la Cola que contienen agua por encima de la tolerancia
        indices = [i for i, valor in enumerate(valores) if valor > EPS_TRANSITO]

        #si no hay agua en la Cola, no hay bloque visible dentro de la tuberia
        if not indices:
            return 0.0, 0.0, 0.0, 0.0

        #obtiene posicion de frente y cola del bloque, volumen total en transito y su utilizacion maxima
        idx_frente = indices[0]
        idx_cola = indices[-1]
        frente = self._progreso_frente(cola, vol_salido)
        cola_p = (n - 1 - idx_cola) / n
        volumen = sum(valores)
        q_max_transito = max(valores) / (intervalo_min * 60.0)
        utilizacion = (
            min(100.0, (q_max_transito / capacidad_max_m3s) * 100.0)
            if capacidad_max_m3s > 0.0
            else 0.0
        )
        return (
            min(1.0, max(0.0, frente)),
            min(1.0, max(0.0, cola_p)),
            volumen,
            min(100.0, max(0.0, utilizacion)),
        )

    #calcula la intensidad de lluvia efectiva para un paso teniendo en cuenta si la lluvia ya se corto
    def _intensidad_paso(
        self,
        escenario: EscenarioLluvia,
        inicio_min: float,
        fin_min: float,
        duracion_lluvia_min: int | None = None,
    ) -> float:
        perfil = escenario.intensidades_mm_h
        if not perfil:
            return 0.0

        #si la lluvia se corto antes o justo al inicio de este paso, ya no entra agua nueva
        fin_lluvia = fin_min
        if duracion_lluvia_min is not None:
            fin_lluvia = min(fin_min, float(duracion_lluvia_min))
            if fin_lluvia <= inicio_min:
                return 0.0

        #si llueve durante todo el paso, devuelve el valor constante o el promedio del perfil
        if fin_lluvia >= fin_min:
            if escenario.es_constante:
                return float(perfil[0])
            return intensidad_media_perfil(perfil, inicio_min, fin_min)

        #si el corte de lluvia cae a mitad del intervalo, pondera la intensidad por la fraccion lluviosa
        fraccion_lluviosa = (fin_lluvia - inicio_min) / (fin_min - inicio_min)
        if escenario.es_constante:
            return float(perfil[0]) * fraccion_lluviosa
        promedio_lluvioso = intensidad_media_perfil(perfil, inicio_min, fin_lluvia)
        return promedio_lluvioso * fraccion_lluviosa

    #ejecuta toda la simulacion paso a paso y devuelve el historial completo en una ListaEnlazada
    def ejecutar(
        self,
        escenario: EscenarioLluvia,
        duracion_min: int | None = None,
        intervalo_min: int | None = None,
        duracion_lluvia_min: int | None = None,
    ) -> ListaEnlazada[EstadoInstante]:
        #usa los parametros indicados o toma los del escenario por defecto y valida que sean positivos
        duracion = duracion_min if duracion_min is not None else escenario.duracion_min
        intervalo = intervalo_min if intervalo_min is not None else escenario.intervalo_min
        if duracion <= 0 or intervalo <= 0:
            raise ValueError("La duración y el intervalo de simulación deben ser positivos.")
        if duracion_lluvia_min is not None and duracion_lluvia_min < 0:
            raise ValueError("La duración de la lluvia no puede ser negativa.")

        #calcula cuantos pasos cubren la duracion total incluyendo un posible ultimo paso parcial
        num_pasos = max(1, math.ceil(duracion / intervalo))

        #reinicia el historial y las colas para garantizar exactamente los mismos resultados al repetir
        self.historial = ListaEnlazada()
        colas_transito, vol_en_tuberia = self._inicializar_colas_transito(intervalo)

        #crea las tablas hash para los recipientes 1 y 2 en cada nodo iniciando en 0
        nodos_ids = self.grafo.obtener_todos_los_nodos()
        almacenado_pozos: TablaHash[str, float] = TablaHash()
        empozado_calle: TablaHash[str, float] = TablaHash()
        for nid in nodos_ids:
            almacenado_pozos.insertar(nid, 0.0)
            empozado_calle.insertar(nid, 0.0)

        #acumuladores globales para comprobar conservacion de masa
        vol_ingresado_acum = 0.0
        vol_descargado_acum = 0.0
        vol_rebosado_acum = 0.0

        #ciclo principal que avanza la red paso a paso
        for paso in range(num_pasos):
            tiempo_min = paso * intervalo
            #ajusta la duracion real de este paso por si el ultimo bloque es parcial
            dt_min = min(intervalo, duracion - tiempo_min)
            if dt_min <= 0:
                break
            dt_seg = dt_min * 60.0
            #fraccion del intervalo nominal que dura este paso para evitar picos falsos en pasos parciales
            fraccion_paso = dt_min / intervalo
            intensidad = self._intensidad_paso(
                escenario,
                float(tiempo_min),
                float(tiempo_min + dt_min),
                duracion_lluvia_min=duracion_lluvia_min,
            )

            #fase 1: saca el agua que ya termino de recorrer cada tuberia y la suma en su nodo destino
            llegadas_por_nodo: TablaHash[str, float] = TablaHash()
            salidas_paso: TablaHash[str, float] = TablaHash()
            for nid in nodos_ids:
                llegadas_por_nodo.insertar(nid, 0.0)

            for tuberia in self.grafo.obtener_todas_las_aristas():
                assert isinstance(tuberia, Tuberia)
                cola_t = colas_transito.obtener(tuberia.id)
                assert cola_t is not None
                vol_frente = cola_t.desencolar()
                #en un paso parcial solo sale la fraccion proporcional y el resto sigue contado en transito
                vol_saliente = vol_frente * fraccion_paso
                salidas_paso.insertar(tuberia.id, vol_saliente)

                #actualiza el volumen que sigue viajando dentro de la tuberia
                vol_actual_t = vol_en_tuberia.obtener(tuberia.id) or 0.0
                vol_en_tuberia.insertar(tuberia.id, vol_actual_t - vol_saliente)

                #acumula las llegadas en el nodo destino resolviendo convergencias de varias tuberias
                acum_dest = llegadas_por_nodo.obtener(tuberia.destino) or 0.0
                llegadas_por_nodo.insertar(tuberia.destino, acum_dest + vol_saliente)

            #fase 2: calcula balance en cada nodo, despacha a salidas y aplica el modelo de 3 recipientes
            estados_tuberias: dict[str, EstadoTuberia] = {}
            vol_descarga_paso = 0.0

            for nid in nodos_ids:
                nodo: NodoRed = self.grafo.obtener_nodo(nid)
                vol_lluvia = 0.0
                #si el nodo es una alcantarilla fuente, inyecta la escorrentia calculada con el metodo racional
                if nodo.tipo == TipoNodo.SOURCE and nodo.area_drenaje_ha > 0.0 and nodo.coef_escorrentia > 0.0:
                    q_lluvia = calcular_caudal_racional(nodo.coef_escorrentia, intensidad, nodo.area_drenaje_ha)
                    vol_lluvia = q_lluvia * dt_seg
                    vol_ingresado_acum += vol_lluvia

                #consulta lo guardado en pozo y calle mas la demanda instantanea nueva que entra en este paso
                vol_previo_pozo = almacenado_pozos.obtener(nid) or 0.0
                vol_previo_calle = empozado_calle.obtener(nid) or 0.0
                vol_llegado = llegadas_por_nodo.obtener(nid) or 0.0
                vol_entrante = vol_llegado + vol_lluvia

                salientes: list[Tuberia] = self.grafo.obtener_aristas_salientes(nid)

                #si es el sumidero PTAR, descarga todo el volumen que llego y limpia el nodo
                if nodo.tipo == TipoNodo.SINK:
                    total_sink = vol_previo_pozo + vol_previo_calle + vol_entrante
                    vol_descarga_paso += total_sink
                    vol_descargado_acum += total_sink
                    almacenado_pozos.insertar(nid, 0.0)
                    empozado_calle.insertar(nid, 0.0)
                    continue

                cap_pozo = self._capacidad_pozo(nodo)
                cap_calle = self._capacidad_empozado(nodo)

                #si es un nodo sin tuberias salientes y no es sumidero, aplica los 3 recipientes sin perder masa
                if not salientes:
                    total_pozo = vol_previo_pozo + vol_entrante
                    pozo_nuevo = min(total_pozo, cap_pozo)
                    sobrante_pozo = total_pozo - pozo_nuevo

                    intento_calle = sobrante_pozo * FRACCION_REBOSE_RETORNABLE
                    calle_con_intento = vol_previo_calle + intento_calle
                    calle_nueva = min(calle_con_intento, cap_calle)
                    rebose = (sobrante_pozo - intento_calle) + (calle_con_intento - calle_nueva)

                    if pozo_nuevo < cap_pozo and calle_nueva > 0.0:
                        transferencia = min(cap_pozo - pozo_nuevo, calle_nueva)
                        pozo_nuevo += transferencia
                        calle_nueva -= transferencia

                    vol_rebosado_acum += rebose
                    almacenado_pozos.insertar(nid, pozo_nuevo)
                    empozado_calle.insertar(nid, calle_nueva)
                    continue

                #reparte el volumen entrante en las tuberias salientes y calcula cuanto cabe y cuanto sobra de capacidad
                demandas = self._distribuir_volumen(vol_entrante, salientes)
                capacidades_vol = [t.capacidad_max_m3s * dt_seg for t in salientes]
                transportado_demanda = [
                    min(vol_dem, cap_vol) for vol_dem, cap_vol in zip(demandas, capacidades_vol)
                ]
                capacidad_remanente = [
                    max(0.0, cap_vol - transportado)
                    for cap_vol, transportado in zip(capacidades_vol, transportado_demanda)
                ]

                #primero aprovecha la capacidad libre de las salidas para vaciar el pozo
                suma_remanente = sum(capacidad_remanente)
                drenado_pozo_total = min(vol_previo_pozo, suma_remanente)
                if suma_remanente > 0.0 and drenado_pozo_total > 0.0:
                    drenado_pozo = [
                        drenado_pozo_total * (remanente / suma_remanente)
                        for remanente in capacidad_remanente
                    ]
                else:
                    drenado_pozo = [0.0 for _ in salientes]
                    drenado_pozo_total = 0.0

                #si todavia queda capacidad libre tras vaciar el pozo, retorna agua desde el empozado de calle
                remanente_calle = [
                    max(0.0, remanente - drenado)
                    for remanente, drenado in zip(capacidad_remanente, drenado_pozo)
                ]
                suma_calle = sum(remanente_calle)
                drenado_calle_total = min(vol_previo_calle, suma_calle)
                if suma_calle > 0.0 and drenado_calle_total > 0.0:
                    drenado_calle = [
                        drenado_calle_total * (remanente / suma_calle)
                        for remanente in remanente_calle
                    ]
                else:
                    drenado_calle = [0.0 for _ in salientes]
                    drenado_calle_total = 0.0

                #despacha el agua hacia cada tuberia saliente y guarda su EstadoTuberia para este paso
                deficit_total = 0.0
                for tuberia, vol_dem, cap_vol, transportado, dren_pozo, dren_calle in zip(
                    salientes,
                    demandas,
                    capacidades_vol,
                    transportado_demanda,
                    drenado_pozo,
                    drenado_calle,
                ):
                    vol_entra = transportado + dren_pozo + dren_calle
                    q_transportado = min(vol_entra / dt_seg, tuberia.capacidad_max_m3s)
                    q_entrante = vol_dem / dt_seg
                    #el caudal demandado nunca es menor que el transportado al vaciar pozos sin lluvia
                    q_demanda = max(q_entrante, q_transportado)
                    utilizacion = min(
                        100.0,
                        calcular_porcentaje_utilizacion(q_transportado, tuberia.capacidad_max_m3s),
                    )
                    exceso = max(0.0, q_demanda - tuberia.capacidad_max_m3s)
                    deficit_total += max(0.0, vol_dem - transportado)

                    #encola el volumen que entro a la tuberia para simular su tiempo de transito
                    cola_t = colas_transito.obtener(tuberia.id)
                    assert cola_t is not None
                    cola_t.encolar(vol_entra)

                    vol_actual_t = vol_en_tuberia.obtener(tuberia.id) or 0.0
                    vol_en_tuberia.insertar(tuberia.id, vol_actual_t + vol_entra)

                    #calcula los datos visuales del bloque de agua en movimiento para la interfaz
                    frente, cola_p, vol_transito, util_transito = self._datos_transito(
                        cola_t,
                        salidas_paso.obtener(tuberia.id) or 0.0,
                        tuberia.capacidad_max_m3s,
                        intervalo,
                    )

                    estados_tuberias[tuberia.id] = EstadoTuberia(
                        tuberia_id=tuberia.id,
                        caudal_m3s=q_transportado,
                        capacidad_max_m3s=tuberia.capacidad_max_m3s,
                        utilizacion_pct=utilizacion,
                        caudal_demanda_m3s=q_demanda,
                        exceso_m3s=exceso,
                        progreso_frente=frente,
                        progreso_cola=cola_p,
                        volumen_en_transito_m3=vol_transito,
                        utilizacion_transito_pct=util_transito,
                    )

                #reparte el deficit en cascada: primero al pozo, luego al empozado retornable y el resto a rebose externo
                pozo_tras_drenaje = vol_previo_pozo - drenado_pozo_total
                espacio_pozo = max(0.0, cap_pozo - pozo_tras_drenaje)
                ingresa_pozo = min(deficit_total, espacio_pozo)
                sobrante_pozo = deficit_total - ingresa_pozo
                pozo_nuevo = pozo_tras_drenaje + ingresa_pozo

                calle_tras_drenaje = vol_previo_calle - drenado_calle_total
                intento_calle = sobrante_pozo * FRACCION_REBOSE_RETORNABLE
                espacio_calle = max(0.0, cap_calle - calle_tras_drenaje)
                ingresa_calle = min(intento_calle, espacio_calle)
                calle_nueva = calle_tras_drenaje + ingresa_calle
                rebose = (sobrante_pozo - intento_calle) + (intento_calle - ingresa_calle)

                #si al pozo le quedo espacio libre y hay charco en la calle, el agua baja al pozo
                if pozo_nuevo < cap_pozo and calle_nueva > 0.0:
                    transferencia = min(cap_pozo - pozo_nuevo, calle_nueva)
                    pozo_nuevo += transferencia
                    calle_nueva -= transferencia

                vol_rebosado_acum += rebose
                almacenado_pozos.insertar(nid, max(0.0, pozo_nuevo))
                empozado_calle.insertar(nid, max(0.0, calle_nueva))

            #fase 3: arma la foto completa del instante actual y la agrega al final de la ListaEnlazada
            vol_transito_total = sum(vol_en_tuberia.valores())
            snapshot_almacenado = {
                nid: (almacenado_pozos.obtener(nid) or 0.0) for nid in nodos_ids
            }
            snapshot_empozado = {
                nid: (empozado_calle.obtener(nid) or 0.0) for nid in nodos_ids
            }
            vol_almacenado_total = sum(snapshot_almacenado.values())
            vol_empozado_total = sum(snapshot_empozado.values())

            estado_paso = EstadoInstante(
                tiempo_min=tiempo_min,
                intensidad_mm_h=intensidad,
                estados_tuberias=estados_tuberias,
                caudal_descarga_ptar_m3s=vol_descarga_paso / dt_seg,
                volumen_almacenado_nodos_m3=snapshot_almacenado,
                almacenado_por_nodo_m3=dict(snapshot_almacenado),
                empozado_por_nodo_m3=dict(snapshot_empozado),
                volumen_ingresado_acumulado_m3=vol_ingresado_acum,
                volumen_en_transito_m3=vol_transito_total,
                volumen_almacenado_total_m3=vol_almacenado_total,
                volumen_empozado_m3=vol_empozado_total,
                volumen_rebosado_m3=vol_rebosado_acum,
                volumen_descargado_acumulado_m3=vol_descargado_acum,
                dt_min=float(dt_min),
            )
            self.historial.agregar_al_final(estado_paso)

        return self.historial

    #permite consultar cualquier instante guardado en la ListaEnlazada del historial
    def obtener_estado(self, paso_indice: int) -> EstadoInstante:
        return self.historial.obtener(paso_indice)

    #recorre todo el historial verificando que el volumen ingresado coincida con la suma de los 5 destinos del sistema
    def verificar_conservacion_masa(self, tolerancia: float = 1e-6) -> tuple[bool, float]:
        error_maximo = 0.0
        for estado in self.historial:
            #suma el agua en tuberias, pozos, empozado, rebose externo y descarga en PTAR
            total_sistema = (
                estado.volumen_en_transito_m3
                + estado.volumen_almacenado_total_m3
                + estado.volumen_empozado_m3
                + estado.volumen_rebosado_m3
                + estado.volumen_descargado_acumulado_m3
            )
            #calcula la diferencia absoluta y guarda el peor error de toda la corrida
            error = abs(estado.volumen_ingresado_acumulado_m3 - total_sistema)
            if error > error_maximo:
                error_maximo = error
        return (error_maximo <= tolerancia, error_maximo)
