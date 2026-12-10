#configuracion global, constantes hidraulicas, escala de colores y coordenadas de dibujo del proyecto

from pathlib import Path

#carpeta raiz del proyecto y carpeta opcional data
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
#busca el excel oficial primero en la raiz y, si no esta ahi, dentro de la carpeta data
ARCHIVO_DATASET_DEFECTO = (
    BASE_DIR / "DataSetBicentenario.xlsx"
    if (BASE_DIR / "DataSetBicentenario.xlsx").exists()
    else DATA_DIR / "DataSetBicentenario.xlsx"
)

#parametros temporales e hidraulicos por defecto para la simulacion
DURACION_DEFECTO_MIN = 60
INTERVALO_DEFECTO_MIN = 1
#velocidad de referencia en m sobre s usada para calcular el tiempo de transito en cada tuberia
VELOCIDAD_REFERENCIA_M_S = 1.0

#tope general heredado de almacenamiento por pozo en metros cubicos para compatibilidad
CAPACIDAD_ALMACENAMIENTO_POZO_M3 = 50.0

#modelo de 3 recipientes por nodo: pozo, empozado retornable en calle y rebose externo
#recipiente 1: volumen util del pozo en m3 segun si el nodo es alcantarilla fuente o pozo intermedio
CAPACIDAD_POZO_FUENTE_M3 = 30.0
CAPACIDAD_POZO_INSPECCION_M3 = 5.0
#porcentaje del sobrante que queda empozado en la calle y puede volver a entrar cuando baje el nivel
FRACCION_REBOSE_RETORNABLE = 0.30
#recipiente 2: capacidad maxima del charco retornable en calle en m3 segun el tipo de nodo
CAPACIDAD_EMPOZADO_FUENTE_M3 = 25.0
CAPACIDAD_EMPOZADO_INSPECCION_M3 = 5.0
#alias conservado por compatibilidad con imports anteriores
CAPACIDAD_MAX_POZO_M3 = CAPACIDAD_ALMACENAMIENTO_POZO_M3

#escala oficial de colores segun porcentaje de utilizacion: limite superior, descripcion y color hexadecimal
ESCALA_COLORES = [
    #0 a 25 por ciento: verde
    (25.0, "Baja utilización", "#2ECC71"),
    #mayor a 25 hasta 50 por ciento: amarillo
    (50.0, "Utilización moderada", "#F1C40F"),
    #mayor a 50 hasta 75 por ciento: naranja
    (75.0, "Utilización alta", "#E67E22"),
    #mayor a 75 hasta 100 por ciento: rojo
    (100.0, "Cercana a la capacidad máxima", "#E74C3C"),
]
#quinto nivel reservado para sobrecarga cuando la demanda supera Qmax: rojo oscuro
COLOR_CAPACIDAD_EXCEDIDA = "#7B1F1F"
ESTADO_CAPACIDAD_EXCEDIDA = "Capacidad excedida"

#coordenadas esquematicas del Anexo 2 para ubicar los 46 nodos en el lienzo cuando el excel no trae x, y
COORDENADAS_ANEXO2: dict[str, tuple[float, float]] = {
    "6": (42, 95), "Q": (31, 95), "R": (53, 95),
    "O": (31, 87), "P": (53, 87),
    "5": (31, 79), "N": (42, 79), "7": (53, 79), "8": (75, 79), "9": (93, 79),
    "26": (31, 70), "25": (42, 70), "M": (53, 70),
    "24": (31, 61), "J": (42, 61), "23": (53, 61), "K": (75, 61), "L": (93, 61),
    "G": (25, 53), "H": (42, 53), "I": (53, 53),
    "3": (33, 45), "F": (42, 45), "12": (53, 45), "11": (75, 45), "10": (93, 45),
    "31": (5, 36), "29": (15, 36), "30": (25, 36), "D": (33, 36), "E": (53, 36),
    "22": (53, 28), "15": (93, 28),
    "C": (15, 24),
    "1": (15, 14), "27": (25, 14), "13": (44, 18), "21": (53, 18), "14": (75, 18),
    "A": (44, 10), "B": (53, 10), "16": (93, 10),
    "19": (44, 2), "20": (53, 2), "18": (75, 2), "17": (93, 2),
}


#devuelve el color hexadecimal y el texto de estado segun la utilizacion y la bandera de sobrecarga
def obtener_color_y_estado(
    porcentaje_utilizacion: float,
    en_sobrecarga: bool = False,
) -> tuple[str, str]:
    #si hubo sobrecarga o la utilizacion supera 100 por ciento, retorna rojo oscuro de capacidad excedida
    if en_sobrecarga or porcentaje_utilizacion > 100.0:
        return COLOR_CAPACIDAD_EXCEDIDA, ESTADO_CAPACIDAD_EXCEDIDA
    #recorre los cuatro rangos de la escala oficial y devuelve el primero que contenga el porcentaje
    for limite, estado, color in ESCALA_COLORES:
        if porcentaje_utilizacion <= limite:
            return color, estado
    return COLOR_CAPACIDAD_EXCEDIDA, ESTADO_CAPACIDAD_EXCEDIDA
