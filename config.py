"""Configuración global y constantes del proyecto Ciudad Bicentenario."""

from pathlib import Path

# Rutas del proyecto
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
ARCHIVO_DATASET_DEFECTO = (
    BASE_DIR / "DataSetBicentenario.xlsx"
    if (BASE_DIR / "DataSetBicentenario.xlsx").exists()
    else DATA_DIR / "DataSetBicentenario.xlsx"
)

# Parámetros por defecto de la simulación temporal
DURACION_DEFECTO_MIN = 60
INTERVALO_DEFECTO_MIN = 1
VELOCIDAD_REFERENCIA_M_S = 1.0  # Supuesto inicial; ajustar según datos del docente

# Capacidad máxima de almacenamiento temporal por pozo de inspección (m³).
# Simplificación académica del modelo: un pozo real no almacena decenas de
# metros cúbicos. Este tope evita que los nodos actúen como embalses infinitos;
# el volumen que no cabe se registra como "volumen rebosado" y se contabiliza
# en la conservación de masa (ver servicios/simulador.py).
CAPACIDAD_ALMACENAMIENTO_POZO_M3 = 50.0

# ---------------------------------------------------------------------------
# Modelo de 3 recipientes por nodo (pozo, empozado retornable y rebose externo)
# ---------------------------------------------------------------------------
# Recipiente 1: volumen útil del pozo según el tipo de nodo.
CAPACIDAD_POZO_FUENTE_M3 = 30.0          # alcantarilla fuente (capta una subcuenca)
CAPACIDAD_POZO_INSPECCION_M3 = 5.0       # cámara de inspección intermedia
# Fracción del sobrante que se empoza en la calle y puede retornar a la red.
FRACCION_REBOSE_RETORNABLE = 0.30
# Recipiente 2: tope del charco retornable en calle, por tipo de nodo.
CAPACIDAD_EMPOZADO_FUENTE_M3 = 25.0
CAPACIDAD_EMPOZADO_INSPECCION_M3 = 5.0
# Alias histórico: se conserva para no romper imports de versiones anteriores.
CAPACIDAD_MAX_POZO_M3 = CAPACIDAD_ALMACENAMIENTO_POZO_M3

# Escala oficial de colores según porcentaje de utilización O_i(t)
# Cada tupla: (limite_superior_inclusivo, nombre_estado, color_hex)
ESCALA_COLORES = [
    (25.0, "Baja utilización", "#2ECC71"),                # 0 - 25 % (Verde)
    (50.0, "Utilización moderada", "#F1C40F"),            # >25 - 50 % (Amarillo)
    (75.0, "Utilización alta", "#E67E22"),                # >50 - 75 % (Naranja)
    (100.0, "Cercana a la capacidad máxima", "#E74C3C"),  # >75 - 100 % (Rojo)
]
COLOR_CAPACIDAD_EXCEDIDA = "#7B1F1F"                      # >100 % (Rojo oscuro)
ESTADO_CAPACIDAD_EXCEDIDA = "Capacidad excedida"

# Coordenadas esquemáticas del Anexo 2 para visualización cuando el archivo no trae (x, y)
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


def obtener_color_y_estado(
    porcentaje_utilizacion: float,
    en_sobrecarga: bool = False,
) -> tuple[str, str]:
    """Devuelve (color_hex, descripcion_estado) para una utilización.

    La escala de cinco niveles de la guía se mantiene intacta. Como la
    utilización transportada ahora está acotada a 100 %, el estado "Capacidad
    excedida" (rojo oscuro) se decide con la bandera ``en_sobrecarga``, que
    refleja si la demanda instantánea superó Qmax. Se conserva también el
    comportamiento histórico para porcentajes > 100.
    """
    if en_sobrecarga or porcentaje_utilizacion > 100.0:
        return COLOR_CAPACIDAD_EXCEDIDA, ESTADO_CAPACIDAD_EXCEDIDA
    for limite, estado, color in ESCALA_COLORES:
        if porcentaje_utilizacion <= limite:
            return color, estado
    return COLOR_CAPACIDAD_EXCEDIDA, ESTADO_CAPACIDAD_EXCEDIDA
