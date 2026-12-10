#modelos de estado inmutable y fotos temporales de la simulacion paso a paso

from dataclasses import dataclass, field


#guarda el estado hidraulico y visual de una sola tuberia en un minuto concreto; es inmutable por frozen=True
@dataclass(frozen=True)
class EstadoTuberia:
    #id de la tuberia a la que pertenece este estado
    tuberia_id: str
    #caudal real transportado por la tuberia en metros cubicos por segundo, topado en Qmax
    caudal_m3s: float
    #capacidad maxima Qmax de la tuberia en metros cubicos por segundo
    capacidad_max_m3s: float
    #porcentaje de uso de capacidad respecto a Qmax, acotado entre 0 y 100
    utilizacion_pct: float
    #caudal total demandado a la tuberia antes de aplicar el tope de Qmax
    caudal_demanda_m3s: float = 0.0
    #caudal sobrante que excede Qmax cuando hay sobrecarga en la tuberia
    exceso_m3s: float = 0.0
    #posicion normalizada entre 0 y 1 del frente delantero del agua para dibujar el avance
    progreso_frente: float = 0.0
    #posicion normalizada entre 0 y 1 de la cola trasera del agua para dibujar el drenaje
    progreso_cola: float = 0.0
    #volumen de agua en metros cubicos que sigue viajando dentro de la tuberia
    volumen_en_transito_m3: float = 0.0
    #porcentaje de llenado visual del bloque de agua en transito respecto a la capacidad de un paso
    utilizacion_transito_pct: float = 0.0

    #alias de exceso_m3s para consultar el caudal demandado que no pudo transportarse
    @property
    def deficit_m3s(self) -> float:
        return self.exceso_m3s

    #retorna True cuando la demanda de la tuberia supera su capacidad maxima Qmax
    @property
    def en_sobrecarga(self) -> bool:
        return self.exceso_m3s > 0.0


#foto completa del estado de toda la red en un paso temporal; cada objeto se guarda en la ListaEnlazada de historial
@dataclass
class EstadoInstante:
    #minuto de inicio de este intervalo temporal
    tiempo_min: int
    #intensidad de lluvia aplicada en este paso en milimetros por hora
    intensidad_mm_h: float = 0.0
    #diccionario que mapea cada id de tuberia a su EstadoTuberia en este paso
    estados_tuberias: dict[str, EstadoTuberia] = field(default_factory=dict)
    #caudal promedio descargado en el sumidero PTAR Punta Canoa durante este paso en m3 por segundo
    caudal_descarga_ptar_m3s: float = 0.0
    #copia del volumen almacenado en cada pozo al final del paso en metros cubicos
    volumen_almacenado_nodos_m3: dict[str, float] = field(default_factory=dict)
    #volumen almacenado por nodo usado por el inspector de tuberia seleccionada en la interfaz
    almacenado_por_nodo_m3: dict[str, float] = field(default_factory=dict)
    #volumen empozado en superficie por nodo usado por el inspector de tuberia seleccionada
    empozado_por_nodo_m3: dict[str, float] = field(default_factory=dict)
    #volumen total de lluvia que ha ingresado al sistema desde el inicio hasta este paso en m3
    volumen_ingresado_acumulado_m3: float = 0.0
    #volumen total de agua que sigue viajando dentro de las tuberias al cierre del paso en m3
    volumen_en_transito_m3: float = 0.0
    #suma del volumen almacenado en todos los pozos de la red al cierre del paso en m3
    volumen_almacenado_total_m3: float = 0.0
    #suma del volumen empozado retornable en calle de todos los nodos al cierre del paso en m3
    volumen_empozado_m3: float = 0.0
    #volumen acumulado de rebose externo que no cupo ni en pozos ni en empozado retornable en m3
    volumen_rebosado_m3: float = 0.0
    #volumen total acumulado que ya llego y se descargo en la PTAR Punta Canoa en m3
    volumen_descargado_acumulado_m3: float = 0.0
    #duracion real en minutos de este paso para manejar bien el ultimo bloque si es parcial
    dt_min: float = 0.0

    #calcula el minuto acumulado al terminar este intervalo sumando tiempo_min mas dt_min
    @property
    def tiempo_fin_min(self) -> int:
        if self.dt_min > 0:
            return int(round(self.tiempo_min + self.dt_min))
        return self.tiempo_min
