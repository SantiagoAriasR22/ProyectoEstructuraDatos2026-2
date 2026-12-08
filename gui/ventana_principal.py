"""Ventana principal de la aplicación de simulación de alcantarillado (Tkinter)."""

from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from config import ARCHIVO_DATASET_DEFECTO, DATA_DIR, VELOCIDAD_REFERENCIA_M_S
from estructuras.grafo import GrafoDirigido
from gui.lienzo_grafo import LienzoGrafo
from gui.panel_comparacion import PanelComparacion
from gui.panel_criticas import PanelCriticas
from modelos.escenario import EscenarioLluvia
from modelos.nodo_red import TipoNodo
from servicios.cargador_datos import ErrorCargaDatos, cargar_red_y_escenarios
from servicios.recorridos import bfs, dfs, reconstruir_camino
from servicios.reportes import ResumenEscenario, analizar_escenario
from servicios.simulador import SimuladorRed


class VentanaPrincipal(tk.Tk):
    
    # Sub-fotogramas por paso de simulación para animar el frente de agua.
    SUBPASOS_ANIMACION = 8

    #Inicializacion de la interfaz grafica
    def __init__(self) -> None:
        super().__init__()
        self.title("Simulación Red de Alcantarillado — Ciudad Bicentenario")
        self.geometry("1260x780")
        self.minsize(1020, 660)

        #Creacion de un controlador para gestionar como se ve la interfaz de la aplicacion, usando el tema "clam"
        estilo = ttk.Style(self)
        if "clam" in estilo.theme_names():
            estilo.theme_use("clam")

        #Declaracion de variables internas de la ventana
        self._grafo: GrafoDirigido | None = None
        self._escenarios: list[EscenarioLluvia] = []
        self._simulador: SimuladorRed | None = None
        self._paso_actual: int = 0
        self._en_reproduccion: bool = False
        self._after_id: str | None = None
        self._subpaso: int = 0
        self._fase_flujo: int = 0
        self._delay_paso: int = 350
        self._tuberia_seleccionada: str | None = None
        self._masa_ok: bool | None = None

        self._construir_ui()

    def _construir_ui(self) -> None:
        #Barra superior: Carga de datos, escenario y parámetros (RF01, RF04, RF05)
        barra_top = ttk.Frame(self, padding=(10, 8))
        barra_top.pack(fill=tk.X)

        #Botones para cargar archivos de entrada desde el explorador de archivos
        ttk.Button(barra_top, text="Cargar Excel (.xlsx)", command=self._dialogo_cargar_excel).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(barra_top, text="Cargar Carpeta CSV", command=self._dialogo_cargar_csv).pack(side=tk.LEFT, padx=(0, 8))

        #Selector del escenario de lluvia (cuando cambia se recalcula la simulacion)
        ttk.Label(barra_top, text="Escenario:").pack(side=tk.LEFT)
        self._var_escenario = tk.StringVar()
        self._combo_escenario = ttk.Combobox(barra_top, textvariable=self._var_escenario, state="readonly", width=18)
        self._combo_escenario.pack(side=tk.LEFT, padx=(4, 8))
        self._combo_escenario.bind("<<ComboboxSelected>>", lambda _e: self._preparar_simulacion())

        #Campos para ajustar la duracion total (5 a 180 min), lluvia e intervalo (1 a 5 min)
        ttk.Label(barra_top, text="Duración (min):").pack(side=tk.LEFT)
        self._var_duracion = tk.IntVar(value=45)
        ttk.Spinbox(barra_top, from_=5, to=180, textvariable=self._var_duracion, width=4).pack(side=tk.LEFT, padx=(4, 6))

        #Duracion de la lluvia (independiente de la duracion total): 0 = sin lluvia,
        #mayor que la duracion total = llueve durante toda la simulacion.
        ttk.Label(barra_top, text="Lluvia (min):").pack(side=tk.LEFT)
        self._var_duracion_lluvia = tk.IntVar(value=45)
        ttk.Spinbox(
            barra_top,
            from_=0,
            to=240,
            textvariable=self._var_duracion_lluvia,
            width=4,
        ).pack(side=tk.LEFT, padx=(4, 6))

        ttk.Label(barra_top, text="Intervalo (min):").pack(side=tk.LEFT)
        self._var_intervalo = tk.IntVar(value=1)
        ttk.Spinbox(barra_top, from_=1, to=5, textvariable=self._var_intervalo, width=3).pack(side=tk.LEFT, padx=(4, 8))

        #Selector de la regla de distribucion para bifurcaciones y boton para recalcular al lado de Intervalo
        self._reglas_distribucion = {
            "Proporcional Capacidad": "proporcional_capacidad",
            "Equitativa": "equitativa",
        }
        ttk.Label(barra_top, text="Distribución:").pack(side=tk.LEFT)
        self._var_regla = tk.StringVar(value="Proporcional Capacidad")
        ttk.Combobox(
            barra_top,
            textvariable=self._var_regla,
            values=tuple(self._reglas_distribucion.keys()),
            state="readonly",
            width=20,
        ).pack(side=tk.LEFT, padx=(4, 8))
        ttk.Button(barra_top, text="Recalcular", command=self._preparar_simulacion).pack(side=tk.LEFT)

        #Barra de control temporal y recorridos BFS/DFS (RF09 + Criterio 2)
        barra_ctrl = ttk.Frame(self, padding=(10, 4))
        barra_ctrl.pack(fill=tk.X)

        #Botones para reproducir, pausar y reiniciar la simulacion
        self._btn_play = ttk.Button(barra_ctrl, text="▶ Iniciar / Reanudar", command=self._iniciar_o_reanudar)
        self._btn_play.pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(barra_ctrl, text="⏸ Pausar", command=self._pausar).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(barra_ctrl, text="↺ Reiniciar", command=self._reiniciar).pack(side=tk.LEFT, padx=(0, 10))

        #Selector de velocidad de animacion en milisegundos entre cada paso
        ttk.Label(barra_ctrl, text="Velocidad (ms):").pack(side=tk.LEFT)
        self._var_velocidad_ms = tk.IntVar(value=350)
        ttk.Combobox(
            barra_ctrl,
            textvariable=self._var_velocidad_ms,
            values=(150, 350, 700, 1200),
            state="readonly",
            width=6,
        ).pack(side=tk.LEFT, padx=(4, 10))

        #Etiqueta del reloj y barra deslizante para moverse entre minutos de la simulacion
        self._lbl_reloj = ttk.Label(barra_ctrl, text="t = 0 min", font=("Segoe UI", 10, "bold"), width=12)
        self._lbl_reloj.pack(side=tk.LEFT, padx=(0, 6))

        self._slider_tiempo = ttk.Scale(
            barra_ctrl,
            from_=0,
            to=1,
            orient=tk.HORIZONTAL,
            command=self._on_mover_slider,
        )
        self._slider_tiempo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 12))

        #Herramienta rapida de recorridos (BFS / DFS / Ruta a PTAR)
        ttk.Label(barra_ctrl, text="Nodo:").pack(side=tk.LEFT)
        self._var_nodo_recorrido = tk.StringVar()
        self._combo_nodo = ttk.Combobox(barra_ctrl, textvariable=self._var_nodo_recorrido, state="readonly", width=6)
        self._combo_nodo.pack(side=tk.LEFT, padx=(4, 4))
        ttk.Button(barra_ctrl, text="BFS", width=5, command=lambda: self._ejecutar_recorrido("bfs")).pack(side=tk.LEFT, padx=2)
        ttk.Button(barra_ctrl, text="DFS", width=5, command=lambda: self._ejecutar_recorrido("dfs")).pack(side=tk.LEFT, padx=2)
        ttk.Button(barra_ctrl, text="Ruta PTAR", command=lambda: self._ejecutar_recorrido("ruta")).pack(side=tk.LEFT, padx=2)
        ttk.Button(barra_ctrl, text="Limpiar", command=lambda: self.lienzo.resaltar_nodos([])).pack(side=tk.LEFT, padx=2)

        #Creacion del contenedor de pestañas, en donde va a ir el mapa del sistema de alcantarillado, y el panel de tuberias criticas
        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=(4, 8))

        tab_sim = ttk.Frame(self._notebook)
        self._notebook.add(tab_sim, text="Simulación de la Red")

        #se divide el frame tab_sim en dos partes, para mostrar el mapa de la red y el panel de tuberias criticas
        panel_dividido = ttk.PanedWindow(tab_sim, orient=tk.HORIZONTAL)
        panel_dividido.pack(fill=tk.BOTH, expand=True)

        #creacion de los dos paneles principales de la pestaña de simulacion, donde se va a mostrar el mapa de la red y el panel de tuberias criticas
        self.lienzo = LienzoGrafo(panel_dividido, on_seleccionar_tuberia=self._seleccionar_tuberia)
        self.panel_criticas = PanelCriticas(panel_dividido, on_seleccionar_tuberia=self._seleccionar_tuberia)

        panel_dividido.add(self.lienzo, weight=3)
        panel_dividido.add(self.panel_criticas, weight=1)

        #se agrega el panel de reportes al notebook
        self.panel_comparacion = PanelComparacion(self._notebook, on_comparar_todos=self._comparar_todos_los_escenarios)
        self._notebook.add(self.panel_comparacion, text="Comparación y Reportes")

        #Creacion de la barra de estado inferior
        self._lbl_status = ttk.Label(self, text="Listo.", relief=tk.SUNKEN, anchor=tk.W, padding=(8, 2))
        self._lbl_status.pack(fill=tk.X, side=tk.BOTTOM)

    #Abre una ventana del explorador para seleccionar un archivo Excel (.xlsx) y cargarlo
    def _dialogo_cargar_excel(self) -> None:
        ruta = filedialog.askopenfilename(
            title="Seleccionar archivo Excel de la red",
            filetypes=[("Excel (*.xlsx)", "*.xlsx")],
        )
        if ruta:
            self._cargar_desde_ruta(Path(ruta))

    #Abre una ventana del explorador para seleccionar una carpeta con archivos CSV y cargarlos
    def _dialogo_cargar_csv(self) -> None:
        ruta = filedialog.askdirectory(title="Seleccionar carpeta con archivos CSV")
        if ruta:
            self._cargar_desde_ruta(Path(ruta))

    #Es la funcion encargada de leer un archivo excel, validar que no tenga errores y actualizar la interfaz
    def _cargar_desde_ruta(self, ruta: Path) -> None:
        #Si habia una simulacion ejecutandose, la pausa antes de seguir con el resto del metodo
        self._pausar()
        try:
            grafo, escenarios = cargar_red_y_escenarios(ruta)
        except ErrorCargaDatos as exc:
            messagebox.showerror("Error al cargar datos", str(exc))
            return

        #Si la lectura es exitosa, se guarda el grafo en self.grafo 
        self._grafo = grafo
        self._escenarios = escenarios
        self._tuberia_seleccionada = None
        #Se llama a la funcion cargar_grafo para que el panel izquierdo dibuje los nodos y las tuberias
        self.lienzo.cargar_grafo(grafo)


        #Ordena los IDs de los nodos alfabeticamente y llena el combobox de recorridos
        nodos_ordenados = sorted(grafo.obtener_todos_los_nodos())
        self._combo_nodo["values"] = nodos_ordenados
        if nodos_ordenados:
            self._var_nodo_recorrido.set(nodos_ordenados[0])

        #Es un ciclo for que recorre la lista de escenarios y agrega cada uno al combobox
        nombres = [f"{e.id} - {e.nombre}" for e in escenarios]
        self._combo_escenario["values"] = nombres
        if escenarios:
            self._combo_escenario.current(0)
            self._var_duracion.set(escenarios[0].duracion_min)
            self._var_duracion_lluvia.set(escenarios[0].duracion_min)
            self._var_intervalo.set(escenarios[0].intervalo_min)
            self._preparar_simulacion()

        #Actualiza la barra inferior de estado con la informacion del dataset cargado
        self._lbl_status.configure(
            text=f"Dataset cargado desde '{ruta.name}': {grafo.cantidad_nodos()} nodos, "
            f"{grafo.cantidad_aristas()} tuberías, {len(escenarios)} escenarios."
        )

    #Es la funcion encargada de obtener el escenario actual, dado el indice del combobox
    def _escenario_actual(self) -> EscenarioLluvia | None:
        idx = self._combo_escenario.current()
        if 0 <= idx < len(self._escenarios):
            return self._escenarios[idx]
        return None

    #Lee y valida que la duracion (5-180 min), el intervalo (1-5 min) y la lluvia (0-240 min) esten en rango
    def _leer_y_validar_parametros(self) -> tuple[int, int, int]:
        try:
            duracion = int(self._var_duracion.get())
            intervalo = int(self._var_intervalo.get())
            duracion_lluvia = int(self._var_duracion_lluvia.get())
        except (tk.TclError, ValueError) as exc:
            raise ValueError("La duración, la lluvia y el intervalo deben ser números enteros válidos.") from exc

        if not (5 <= duracion <= 180):
            raise ValueError("La duración de la simulación debe estar entre 5 y 180 minutos (3 horas máximo).")
        if not (0 <= duracion_lluvia <= 240):
            raise ValueError("La duración de la lluvia debe estar entre 0 y 240 minutos.")
        if not (1 <= intervalo <= 5):
            raise ValueError("El intervalo debe estar entre 1 y 5 minutos.")
        return duracion, intervalo, duracion_lluvia

    #Esta funcion calcula toda la simulacion de golpe en segundo plano, cada vez que se escoge un escenario o se presiona recalcular
    def _preparar_simulacion(self) -> None:
        #Si habia una simulacion en ejecucion, la detiene
        self._pausar()
        #Obtiene el escenario de lluvia actual
        escenario = self._escenario_actual()
        #Si no hay un grafo o escenario, retorna
        if self._grafo is None or escenario is None:
            return

        try:
            #Obtiene y valida la duracion, el intervalo y la duracion de la lluvia
            duracion, intervalo, duracion_lluvia = self._leer_y_validar_parametros()
            #Crea un objeto simulador nuevo, pasandole el grafo actual, la velocidad de referencia 
            sim = SimuladorRed(
                self._grafo,
                velocidad_referencia_ms=VELOCIDAD_REFERENCIA_M_S,
                regla_distribucion=self._reglas_distribucion.get(self._var_regla.get(), "proporcional_capacidad"),
            )
            #Ejecuta la simulacion hasta la duracion total; la lluvia puede cesar antes
            sim.ejecutar(
                escenario,
                duracion_min=duracion,
                intervalo_min=intervalo,
                duracion_lluvia_min=duracion_lluvia,
            )
            #Verifica que durante la simulacion no se haya perdido ni creado agua
            ok_masa, _ = sim.verificar_conservacion_masa()
        except ValueError as exc:
            messagebox.showerror("Parámetros inválidos", str(exc))
            return

        #Se actualizan las variables si la simulacion salio bien
        self._simulador = sim
        self._masa_ok = ok_masa
        self._paso_actual = 0
        self._subpaso = 0
        self._fase_flujo = 0
        self._delay_paso = max(50, int(self._var_velocidad_ms.get()))

        #Ajusta la barra deslizante al minuto 0 
        max_idx = max(0, len(sim.historial) - 1)
        self._slider_tiempo.configure(from_=0, to=max_idx)
        self._mostrar_paso(0)

        #Deja disponible el escenario actual en la pestaña de Comparación/Reportes
        #sin obligar a ejecutar los cinco escenarios.
        resumen_actual = analizar_escenario(
            escenario,
            sim.historial,
            duracion_lluvia_min=duracion_lluvia,
        )
        self.panel_comparacion.registrar_escenario_actual(resumen_actual)

    #Esta funcion se encarga de mostrar un minuto en concreto de la simulacion
    def _mostrar_paso(self, indice: int, actualizar_lienzo: bool = True) -> None:
        #Primero verifica que exista una simulacion o si el historial de estados tiene algo guardado
        if self._simulador is None or self._simulador.historial.esta_vacia():
            return
        
        max_idx = len(self._simulador.historial) - 1
        #Sirve para evitar que el numero del indice sea mayor o menor al numero de pasos de la simulacion
        indice = max(0, min(indice, max_idx))
        #Guarda en memoria en que minuto o paso me encuentro exactamente
        self._paso_actual = indice

        #Obtiene los datos de la simulacion en ese minuto
        estado = self._simulador.obtener_estado(indice)
        escenario = self._escenario_actual()
        nombre = escenario.nombre if escenario is not None else ""

        #Actualiza la etiqueta de tiempo (minuto acumulado al cierre del intervalo), la barra deslizante, el lienzo y el panel de tuberias criticas
        self._lbl_reloj.configure(text=f"t = {estado.tiempo_fin_min} min")
        self._slider_tiempo.set(indice)
        if actualizar_lienzo:
            self.lienzo.actualizar_estado(estado, None, 0.0, self._fase_flujo)
        self.panel_criticas.actualizar_instante(estado, nombre, self._masa_ok)

        #En caso de que haya una tuberia seleccionada, se actualiza para mostrar sus datos
        if self._tuberia_seleccionada is not None and self._grafo is not None:
            tub = self._grafo.obtener_arista(self._tuberia_seleccionada)
            self.panel_criticas.mostrar_tuberia(tub, estado)

    def _iniciar_o_reanudar(self) -> None:
        #Si no hay simulacion calculada, intenta calcularla
        if self._simulador is None:
            self._preparar_simulacion()
        #No hace nada en caso de que no haya un archivo cargado o si ya hay una simulacion corriendo
        if self._simulador is None or self._en_reproduccion:
            return
        #Es como darle play a un video de youtube que ya finalizo, reinicia la simulacion
        if self._paso_actual >= len(self._simulador.historial) - 1:
            self._paso_actual = 0
        #Da inicio a la simulacion animada
        self._en_reproduccion = True
        self._subpaso = 0
        self._delay_paso = max(50, int(self._var_velocidad_ms.get()))
        self._programar_subpaso()

    def _programar_subpaso(self) -> None:
        """Avanza un sub-fotograma de la animación entre dos instantes."""
        #Verifica si la simulacion esta pausada o si no hay simulacion
        if not self._en_reproduccion or self._simulador is None:
            return

        total = len(self._simulador.historial)
        actual = self._paso_actual
        siguiente = min(actual + 1, total - 1)

        #Los widgets pesados se actualizan solo al inicio de cada paso entero
        if self._subpaso == 0:
            self._mostrar_paso(actual, actualizar_lienzo=False)

        estado_actual = self._simulador.obtener_estado(actual)
        estado_siguiente = self._simulador.obtener_estado(siguiente)
        self._fase_flujo += 1
        alpha = (self._subpaso + 1) / self.SUBPASOS_ANIMACION
        self.lienzo.actualizar_estado(
            estado_actual,
            estado_siguiente,
            alpha=alpha,
            fase_flujo=self._fase_flujo,
        )

        self._subpaso += 1
        if self._subpaso >= self.SUBPASOS_ANIMACION:
            self._subpaso = 0
            if actual < total - 1:
                self._paso_actual = actual + 1
                self._delay_paso = max(50, int(self._var_velocidad_ms.get()))
            else:
                self._en_reproduccion = False
                self._after_id = None
                self._mostrar_paso(actual)
                return

        delay_subpaso = max(20, self._delay_paso // self.SUBPASOS_ANIMACION)
        self._after_id = self.after(delay_subpaso, self._programar_subpaso)


    def _pausar(self) -> None:
        self._en_reproduccion = False
        self._subpaso = 0
        #Revisa si hay un paso de la simulacion corriendo 
        if self._after_id is not None:
            #Si es asi, cancela la simulacion
            self.after_cancel(self._after_id)
            self._after_id = None

    #Pausa la simulacion y devuelve la vista al minuto 0
    def _reiniciar(self) -> None:
        self._pausar()
        self._subpaso = 0
        self._mostrar_paso(0)

    #Esta funcion se ejecuta automaticamente cada vez que se arrastra la barra deslizante
    def _on_mover_slider(self, valor: str) -> None:
        #Si la simulacion esta en play, ignora el movimiento del slider, para evitar conflictos
        if self._en_reproduccion or self._simulador is None:
            return
        #Convierte el valor que obtuvo del slider en un numero entero que representa el minuto en que esta la simulacion
        idx = int(round(float(valor)))
        #Si el minuto no es el mismo en el que esta actualmente, muestra el minuto correspondiente
        if idx != self._paso_actual:
            self._subpaso = 0
            self._mostrar_paso(idx)

    
    #Se ejecuta cuando el usuario hace clic en una tuberia del grafo o de la tabla de tuberias criticas
    def _seleccionar_tuberia(self, tuberia_id: str) -> None:
        self._tuberia_seleccionada = tuberia_id
        #Resalta la tuberia en el mapa
        self.lienzo.seleccionar_tuberia(tuberia_id)
        #Si hay un grafo cargado, busca la tuberia y su estado en el minuto actual para mostrarlos en el panel derecho
        if self._grafo is not None:
            tub = self._grafo.obtener_arista(tuberia_id)
            estado = self._simulador.obtener_estado(self._paso_actual) if self._simulador else None
            self.panel_criticas.mostrar_tuberia(tub, estado)

    #Ejecuta BFS, DFS o reconstruccion de ruta hasta la PTAR desde el nodo seleccionado en el combobox
    def _ejecutar_recorrido(self, tipo: str) -> None:
        if self._grafo is None:
            return
        inicio = self._var_nodo_recorrido.get()
        if not inicio:
            return

        #Recorrido en amplitud (BFS) y resalta los nodos visitados en el grafo
        if tipo == "bfs":
            orden = bfs(self._grafo, inicio)
            self.lienzo.resaltar_nodos(orden)
            self._lbl_status.configure(text=f"BFS desde '{inicio}' ({len(orden)} nodos): {', '.join(orden)}")
        #Recorrido en profundidad (DFS) y resalta los nodos visitados en el grafo
        elif tipo == "dfs":
            orden = dfs(self._grafo, inicio)
            self.lienzo.resaltar_nodos(orden)
            self._lbl_status.configure(text=f"DFS desde '{inicio}' ({len(orden)} nodos): {', '.join(orden)}")
        #Busca los nodos sumidero (PTAR) y traza el camino dirigido desde el nodo inicial
        elif tipo == "ruta":
            sinks = [
                nid for nid in self._grafo.obtener_todos_los_nodos()
                if self._grafo.obtener_nodo(nid).tipo == TipoNodo.SINK
            ]
            if not sinks:
                messagebox.showinfo("Ruta PTAR", "No hay nodos sumidero (SINK) definidos en la red.")
                return
            camino = reconstruir_camino(self._grafo, inicio, sinks[0])
            self.lienzo.resaltar_nodos(camino)
            if camino:
                self._lbl_status.configure(text=f"Ruta '{inicio}' → PTAR '{sinks[0]}': {' → '.join(camino)}")
            else:
                self._lbl_status.configure(text=f"No existe ruta dirigida desde '{inicio}' hasta '{sinks[0]}'.")

    #Ejecuta la simulacion para todos los escenarios cargados y devuelve sus resumenes para compararlos
    def _comparar_todos_los_escenarios(self) -> list[ResumenEscenario]:
        if self._grafo is None or not self._escenarios:
            return []
        try:
            duracion, intervalo, duracion_lluvia = self._leer_y_validar_parametros()
        except ValueError as exc:
            messagebox.showerror("Parámetros inválidos", str(exc))
            return []
        resumenes: list[ResumenEscenario] = []
        #Recorre cada escenario, lo simula con la duración/intervalo/lluvia activos y guarda el análisis
        for esc in self._escenarios:
            sim = SimuladorRed(
                self._grafo,
                velocidad_referencia_ms=VELOCIDAD_REFERENCIA_M_S,
                regla_distribucion=self._reglas_distribucion.get(self._var_regla.get(), "proporcional_capacidad"),
            )
            historial = sim.ejecutar(
                esc,
                duracion_min=duracion,
                intervalo_min=intervalo,
                duracion_lluvia_min=duracion_lluvia,
            )
            resumenes.append(
                analizar_escenario(
                    esc,
                    historial,
                    duracion_lluvia_min=duracion_lluvia,
                )
            )
        return resumenes


def iniciar_aplicacion() -> None:
    """Crea y lanza la ventana principal"""
    app = VentanaPrincipal()
    app.mainloop()
