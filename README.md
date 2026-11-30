# Simulación de la Red de Alcantarillado — Ciudad Bicentenario

Proyecto final de **Estructuras de Datos** en Python. Simula y visualiza el comportamiento temporal del flujo de agua en la red de alcantarillado de Ciudad Bicentenario (Cartagena de Indias) hasta la PTAR de Punta Canoa bajo distintos escenarios de lluvia.

## Estructura del proyecto

- `estructuras/`: Estructuras de datos implementadas desde cero (`ListaEnlazada`, `Pila`, `Cola`, `TablaHash`, `GrafoDirigido`).
- `modelos/`: Entidades del dominio (`NodoRed`, `Tuberia`, `Escenario`, `EstadoInstante`).
- `servicios/`: Carga de datos, recorridos (`BFS`/`DFS`), motor de simulación y generación de reportes.
- `gui/`: Interfaz gráfica de usuario.
- `tests/`: Pruebas unitarias y de validación.
- `data/`: Archivos de entrada suministrados por el docente (`DataSetBicentenario.xlsx` o `.csv`).

## Ejecución

```powershell
# Crear y activar entorno virtual (solo la primera vez)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Ejecutar la aplicación
python main.py

# Ejecutar pruebas
python -m unittest discover -s tests -v
```

## Supuestos del modelo (por documentar)
- **Velocidad de referencia ($V_i$):** Por definir según los parámetros del dataset.
- **Regla de distribución en bifurcaciones:** Por definir.
- **Gestión de excesos ($O_i(t) > 100\%$):** Almacenamiento/acumulación sin pérdida de masa.

