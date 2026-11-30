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
    """Interfaz gráfica principal que integra grafo, simulación temporal, recorridos y reportes."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Simulación Red de Alcantarillado — Ciudad Bicentenario")
        self.geometry("1260x780")
        self.minsize(1020, 660)

        estilo = ttk.Style(self)
        if "clam" in estilo.theme_names():
            estilo.theme_use("clam")

        self._grafo: GrafoDirigido | None = None
        self._escenarios: list[EscenarioLluvia] = []
        self._simulador: SimuladorRed | None = None
        self._paso_actual: int = 0
        self._en_reproduccion: bool = False
        self._after_id: str | None = None
        self._tuberia_seleccionada: str | None = None
        self._masa_ok: bool | None = None

        self._construir_ui()
        self._cargar_dataset_inicial()

    def _construir_ui(self) -> None:
        # Barra superior: Carga de datos, escenario y parámetros (RF01, RF04, RF05)
        barra_top = ttk.Frame(self, padding=(10, 8))
        barra_top.pack(fill=tk.X)

        ttk.Button(barra_top, text="Cargar Excel (.xlsx)", command=self._dialogo_cargar_excel).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(barra_top, text="Cargar Carpeta CSV", command=self._dialogo_cargar_csv).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(barra_top, text="Escenario:").pack(side=tk.LEFT)
        self._var_escenario = tk.StringVar()
        self._combo_escenario = ttk.Combobox(barra_top, textvariable=self._var_escenario, state="readonly", width=22)
        self._combo_escenario.pack(side=tk.LEFT, padx=(4, 10))
        self._combo_escenario.bind("<<ComboboxSelected>>", lambda _e: self._preparar_simulacion())

        ttk.Label(barra_top, text="Duración (min):").pack(side=tk.LEFT)
        self._var_duracion = tk.IntVar(value=45)
        ttk.Spinbox(barra_top, from_=5, to=240, textvariable=self._var_duracion, width=5).pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(barra_top, text="Intervalo (min):").pack(side=tk.LEFT)
        self._var_intervalo = tk.IntVar(value=1)
        ttk.Spinbox(barra_top, from_=1, to=15, textvariable=self._var_intervalo, width=4).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Label(barra_top, text="Distribución:").pack(side=tk.LEFT)
        self._var_regla = tk.StringVar(value="proporcional_capacidad")
        ttk.Combobox(
            barra_top,
            textvariable=self._var_regla,
            values=("proporcional_capacidad", "equitativa"),
            state="readonly",
            width=20,
        ).pack(side=tk.LEFT, padx=(4, 10))

        ttk.Button(barra_top, text="Recalcular", command=self._preparar_simulacion).pack(side=tk.LEFT)

        # Barra de control temporal y recorridos BFS/DFS (RF09 + Criterio 2)
        barra_ctrl = ttk.Frame(self, padding=(10, 4))
        barra_ctrl.pack(fill=tk.X)

        self._btn_play = ttk.Button(barra_ctrl, text="▶ Iniciar / Reanudar", command=self._iniciar_o_reanudar)
        self._btn_play.pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(barra_ctrl, text="⏸ Pausar", command=self._pausar).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(barra_ctrl, text="↺ Reiniciar", command=self._reiniciar).pack(side=tk.LEFT, padx=(0, 10))

        ttk.Label(barra_ctrl, text="Velocidad:").pack(side=tk.LEFT)
        self._var_velocidad_ms = tk.IntVar(value=350)
        ttk.Combobox(
            barra_ctrl,
            textvariable=self._var_velocidad_ms,
            values=(150, 350, 700, 1200),
            state="readonly",
            width=6,
        ).pack(side=tk.LEFT, padx=(4, 10))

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

        # Herramienta rápida de recorridos (BFS / DFS / Ruta a PTAR)
        ttk.Label(barra_ctrl, text="Nodo:").pack(side=tk.LEFT)
        self._var_nodo_recorrido = tk.StringVar()
        self._combo_nodo = ttk.Combobox(barra_ctrl, textvariable=self._var_nodo_recorrido, state="readonly", width=6)
        self._combo_nodo.pack(side=tk.LEFT, padx=(4, 4))
        ttk.Button(barra_ctrl, text="BFS", width=5, command=lambda: self._ejecutar_recorrido("bfs")).pack(side=tk.LEFT, padx=2)
        ttk.Button(barra_ctrl, text="DFS", width=5, command=lambda: self._ejecutar_recorrido("dfs")).pack(side=tk.LEFT, padx=2)
        ttk.Button(barra_ctrl, text="Ruta PTAR", command=lambda: self._ejecutar_recorrido("ruta")).pack(side=tk.LEFT, padx=2)
        ttk.Button(barra_ctrl, text="Limpiar", command=lambda: self.lienzo.resaltar_nodos([])).pack(side=tk.LEFT, padx=2)

        # Pestañas principales
        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=(4, 8))

        tab_sim = ttk.Frame(self._notebook)
        self._notebook.add(tab_sim, text="Simulación de la Red")

        panel_dividido = ttk.PanedWindow(tab_sim, orient=tk.HORIZONTAL)
        panel_dividido.pack(fill=tk.BOTH, expand=True)

        self.lienzo = LienzoGrafo(panel_dividido, on_seleccionar_tuberia=self._seleccionar_tuberia)
        self.panel_criticas = PanelCriticas(panel_dividido, on_seleccionar_tuberia=self._seleccionar_tuberia)

        panel_dividido.add(self.lienzo, weight=3)
        panel_dividido.add(self.panel_criticas, weight=1)

        self.panel_comparacion = PanelComparacion(self._notebook, on_comparar_todos=self._comparar_todos_los_escenarios)
        self._notebook.add(self.panel_comparacion, text="Comparación y Reportes")

        # Barra de estado inferior
        self._lbl_status = ttk.Label(self, text="Listo.", relief=tk.SUNKEN, anchor=tk.W, padding=(8, 2))
        self._lbl_status.pack(fill=tk.X, side=tk.BOTTOM)

    def _cargar_dataset_inicial(self) -> None:
        demo_csv = DATA_DIR / "demo_bicentenario"
        if ARCHIVO_DATASET_DEFECTO.exists():
            self._cargar_desde_ruta(ARCHIVO_DATASET_DEFECTO)
        elif demo_csv.exists():
            self._cargar_desde_ruta(demo_csv)

    def _dialogo_cargar_excel(self) -> None:
        ruta = filedialog.askopenfilename(
            title="Seleccionar archivo Excel de la red",
            filetypes=[("Excel (*.xlsx)", "*.xlsx")],
        )
        if ruta:
            self._cargar_desde_ruta(Path(ruta))

    def _dialogo_cargar_csv(self) -> None:
        ruta = filedialog.askdirectory(title="Seleccionar carpeta con archivos CSV")
        if ruta:
            self._cargar_desde_ruta(Path(ruta))

    def _cargar_desde_ruta(self, ruta: Path) -> None:
        self._pausar()
        try:
            grafo, escenarios = cargar_red_y_escenarios(ruta)
        except ErrorCargaDatos as exc:
            messagebox.showerror("Error al cargar datos", str(exc))
            return

        self._grafo = grafo
        self._escenarios = escenarios
        self._tuberia_seleccionada = None
        self.lienzo.cargar_grafo(grafo)

        nodos_ordenados = sorted(grafo.obtener_todos_los_nodos())
        self._combo_nodo["values"] = nodos_ordenados
        if nodos_ordenados:
            self._var_nodo_recorrido.set(nodos_ordenados[0])

        nombres = [f"{e.id} - {e.nombre}" for e in escenarios]
        self._combo_escenario["values"] = nombres
        if escenarios:
            self._combo_escenario.current(0)
            self._var_duracion.set(escenarios[0].duracion_min)
            self._var_intervalo.set(escenarios[0].intervalo_min)
            self._preparar_simulacion()

        self._lbl_status.configure(
            text=f"Dataset cargado desde '{ruta.name}': {grafo.cantidad_nodos()} nodos, "
            f"{grafo.cantidad_aristas()} tuberías, {len(escenarios)} escenarios."
        )

    def _escenario_actual(self) -> EscenarioLluvia | None:
        idx = self._combo_escenario.current()
        if 0 <= idx < len(self._escenarios):
            return self._escenarios[idx]
        return None

    def _preparar_simulacion(self) -> None:
        self._pausar()
        escenario = self._escenario_actual()
        if self._grafo is None or escenario is None:
            return

        try:
            duracion = int(self._var_duracion.get())
            intervalo = int(self._var_intervalo.get())
            sim = SimuladorRed(
                self._grafo,
                velocidad_referencia_ms=VELOCIDAD_REFERENCIA_M_S,
                regla_distribucion=self._var_regla.get(),
            )
            sim.ejecutar(escenario, duracion_min=duracion, intervalo_min=intervalo)
            ok_masa, _ = sim.verificar_conservacion_masa()
        except ValueError as exc:
            messagebox.showerror("Parámetros inválidos", str(exc))
            return

        self._simulador = sim
        self._masa_ok = ok_masa
        self._paso_actual = 0

        max_idx = max(0, len(sim.historial) - 1)
        self._slider_tiempo.configure(from_=0, to=max_idx)
        self._mostrar_paso(0)

    def _mostrar_paso(self, indice: int) -> None:
        if self._simulador is None or self._simulador.historial.esta_vacia():
            return
        max_idx = len(self._simulador.historial) - 1
        indice = max(0, min(indice, max_idx))
        self._paso_actual = indice

        estado = self._simulador.obtener_estado(indice)
        escenario = self._escenario_actual()
        nombre = escenario.nombre if escenario is not None else ""

        self._lbl_reloj.configure(text=f"t = {estado.tiempo_min} min")
        self._slider_tiempo.set(indice)
        self.lienzo.actualizar_estado(estado)
        self.panel_criticas.actualizar_instante(estado, nombre, self._masa_ok)

        if self._tuberia_seleccionada is not None and self._grafo is not None:
            tub = self._grafo.obtener_arista(self._tuberia_seleccionada)
            self.panel_criticas.mostrar_tuberia(tub, estado)

    def _iniciar_o_reanudar(self) -> None:
        if self._simulador is None:
            self._preparar_simulacion()
        if self._simulador is None or self._en_reproduccion:
            return
        if self._paso_actual >= len(self._simulador.historial) - 1:
            self._paso_actual = 0
        self._en_reproduccion = True
        self._programar_siguiente_paso()

    def _programar_siguiente_paso(self) -> None:
        if not self._en_reproduccion or self._simulador is None:
            return
        self._mostrar_paso(self._paso_actual)
        if self._paso_actual < len(self._simulador.historial) - 1:
            self._paso_actual += 1
            delay = max(50, int(self._var_velocidad_ms.get()))
            self._after_id = self.after(delay, self._programar_siguiente_paso)
        else:
            self._en_reproduccion = False
            self._after_id = None

    def _pausar(self) -> None:
        self._en_reproduccion = False
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None

    def _reiniciar(self) -> None:
        self._pausar()
        self._mostrar_paso(0)

    def _on_mover_slider(self, valor: str) -> None:
        if self._en_reproduccion or self._simulador is None:
            return
        idx = int(round(float(valor)))
        if idx != self._paso_actual:
            self._mostrar_paso(idx)

    def _seleccionar_tuberia(self, tuberia_id: str) -> None:
        self._tuberia_seleccionada = tuberia_id
        self.lienzo.seleccionar_tuberia(tuberia_id)
        if self._grafo is not None:
            tub = self._grafo.obtener_arista(tuberia_id)
            estado = self._simulador.obtener_estado(self._paso_actual) if self._simulador else None
            self.panel_criticas.mostrar_tuberia(tub, estado)

    def _ejecutar_recorrido(self, tipo: str) -> None:
        if self._grafo is None:
            return
        inicio = self._var_nodo_recorrido.get()
        if not inicio:
            return

        if tipo == "bfs":
            orden = bfs(self._grafo, inicio)
            self.lienzo.resaltar_nodos(orden)
            self._lbl_status.configure(text=f"BFS desde '{inicio}' ({len(orden)} nodos): {' → '.join(orden)}")
        elif tipo == "dfs":
            orden = dfs(self._grafo, inicio)
            self.lienzo.resaltar_nodos(orden)
            self._lbl_status.configure(text=f"DFS desde '{inicio}' ({len(orden)} nodos): {' → '.join(orden)}")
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

    def _comparar_todos_los_escenarios(self) -> list[ResumenEscenario]:
        if self._grafo is None or not self._escenarios:
            return []
        resumenes: list[ResumenEscenario] = []
        for esc in self._escenarios:
            sim = SimuladorRed(
                self._grafo,
                velocidad_referencia_ms=VELOCIDAD_REFERENCIA_M_S,
                regla_distribucion=self._var_regla.get(),
            )
            historial = sim.ejecutar(esc)
            resumenes.append(analizar_escenario(esc, historial))
        return resumenes


def iniciar_aplicacion() -> None:
    """Crea y lanza la ventana principal."""
    app = VentanaPrincipal()
    app.mainloop()
