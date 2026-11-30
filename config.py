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


def obtener_color_y_estado(porcentaje_utilizacion: float) -> tuple[str, str]:
    """Devuelve (color_hex, descripcion_estado) para un porcentaje de utilización."""
    for limite, estado, color in ESCALA_COLORES:
        if porcentaje_utilizacion <= limite:
            return color, estado
    return COLOR_CAPACIDAD_EXCEDIDA, ESTADO_CAPACIDAD_EXCEDIDA
