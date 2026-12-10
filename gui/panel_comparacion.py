#panel de comparacion entre escenarios, graficas temporales en Matplotlib y exportacion de reportes

from __future__ import annotations

import re
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from config import COLOR_CAPACIDAD_EXCEDIDA, ESCALA_COLORES
from servicios.reportes import (
    ResumenEscenario,
    comparar_escenarios,
    exportar_reporte_archivo,
    generar_reporte_comparativo,
    generar_reporte_escenario,
)

#etiquetas exactas de las metricas disponibles en la sub-pestana de evolucion por tuberia
MODO_CAUDAL = "Caudal transportado vs. Qmax (m³/s)"
MODO_UTILIZACION = "Utilización (%)"
MODO_VOLUMEN = "Volumen acumulado transportado (m³)"

#etiquetas exactas de las metricas disponibles en la sub-pestana comparativa entre escenarios
COMP_PTAR = "Descarga PTAR Punta Canoa (m³/s)"
COMP_REBOSE = "Volumen rebosado acumulado (m³)"
COMP_SOBRECARGA = "Tuberías en sobrecarga por minuto"
COMP_TUBERIA = "Tubería seleccionada en todos los escenarios"

#bandas horizontales de fondo usadas en la grafica de utilizacion segun la escala de colores oficial
BANDAS_UTILIZACION = [
    (0.0, 25.0, ESCALA_COLORES[0][2]),
    (25.0, 50.0, ESCALA_COLORES[1][2]),
    (50.0, 75.0, ESCALA_COLORES[2][2]),
    (75.0, 100.0, ESCALA_COLORES[3][2]),
]


#extrae letras y numero de un id como P10 para ordenar P1, P2, ..., P10 de forma natural y no alfabetica
def _clave_natural(tuberia_id: str) -> tuple[Any, ...]:
    coincidencia = re.match(r"([A-Za-z]*)(\d+)(.*)", tuberia_id)
    if coincidencia is None:
        return (tuberia_id.lower(), 0, "")
    return (
        coincidencia.group(1).lower(),
        int(coincidencia.group(2)),
        coincidencia.group(3).lower(),
    )


#convierte los minutos de inicio de cada intervalo en su minuto de cierre t_fin para alinear el eje X con la simulacion
def _tiempos_fin_intervalo(
    tiempos_min: list[int],
    duracion_simulada_min: int | None = None,
) -> list[int]:
    if not tiempos_min:
        return []
    #si ya viene desplazado con primer valor mayor que cero, se devuelve tal cual para no moverlo dos veces
    if tiempos_min[0] > 0:
        return list(tiempos_min)

    #calcula el tamano del paso dt a partir de los dos primeros puntos o de la duracion simulada
    if len(tiempos_min) >= 2:
        dt = tiempos_min[1] - tiempos_min[0]
    elif duracion_simulada_min is not None and duracion_simulada_min > 0:
        dt = duracion_simulada_min
    else:
        dt = 1

    #acota el cierre del ultimo intervalo a duracion_simulada_min por si el ultimo bloque fue parcial
    acotar = (
        duracion_simulada_min is not None
        and duracion_simulada_min > tiempos_min[-1]
    )
    t_fines: list[int] = []
    for t in tiempos_min:
        t_fin = t + dt
        if acotar:
            assert duracion_simulada_min is not None
            t_fin = min(t_fin, duracion_simulada_min)
        t_fines.append(t_fin)
    return t_fines


#alinea una serie acumulada al cierre de cada intervalo y le antepone el origen 0, 0.0
def _serie_acumulada_con_origen(
    tiempos_min: list[int],
    valores: list[float],
    duracion_simulada_min: int | None = None,
) -> tuple[list[int], list[float]]:
    if not tiempos_min or not valores:
        return ([], [])

    t_fines = _tiempos_fin_intervalo(tiempos_min, duracion_simulada_min)
    x_alineado = [0] + t_fines
    y_alineado = [0.0] + [float(v) for v in valores]
    return (x_alineado, y_alineado)


#pestana completa de comparacion, analisis grafico en Matplotlib y exportacion de resultados
class PanelComparacion(ttk.Frame):

    #inicializa estado interno, variables de los combos y construye toda la interfaz del panel
    def __init__(
        self,
        parent: tk.Misc,
        on_comparar_todos: Callable[[], list[ResumenEscenario]],
    ) -> None:
        super().__init__(parent, padding=8)
        self._on_comparar_todos = on_comparar_todos
        self._ultimo_reporte: str = ""
        self._reporte_es_comparativo: bool = False
        self._resumenes: dict[str, ResumenEscenario] = {}
        self._ids_orden: list[str] = []

        self._fig_tuberia: Figure | None = None
        self._fig_comparativa: Figure | None = None

        #variables de Tkinter enlazadas a los selectores y casillas de las graficas
        self._var_escenario = tk.StringVar()
        self._var_tuberia = tk.StringVar()
        self._var_metrica = tk.StringVar(value=MODO_CAUDAL)
        self._var_metrica_comp = tk.StringVar(value=COMP_PTAR)
        self._var_demanda = tk.BooleanVar(value=False)

        self._construir_ui()
        self._dibujar_tuberia()
        self._dibujar_comparativa()

    #arma la barra de botones superior, la tabla comparativa y el notebook con las tres sub-pestanas
    def _construir_ui(self) -> None:
        barra = ttk.Frame(self)
        barra.pack(fill=tk.X, pady=(0, 6))

        ttk.Button(
            barra,
            text="Ejecutar y Comparar Todos los Escenarios",
            command=self.ejecutar_comparacion,
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            barra,
            text="Exportar Reporte (.txt)",
            command=self._exportar_reporte,
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            barra,
            text="Exportar Gráfica (.png)",
            command=self._exportar_grafica,
        ).pack(side=tk.LEFT)

        self._construir_tabla()

        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill=tk.BOTH, expand=True)

        self._construir_tab_tuberia()
        self._construir_tab_comparativa()
        self._construir_tab_reporte()

    #crea la tabla resumen superior donde se listan los escenarios ordenados por exigencia hidraulica
    def _construir_tabla(self) -> None:
        marco = ttk.Frame(self)
        marco.pack(fill=tk.X, pady=(0, 6))

        columnas = ("escenario", "uso_max", "critica", "sobrecargadas", "q_ptar", "vol_ptar", "rebose")
        self.tabla = ttk.Treeview(marco, columns=columnas, show="headings", height=6)
        self.tabla.heading("escenario", text="Escenario")
        self.tabla.heading("uso_max", text="Uso Máx (%)")
        self.tabla.heading("critica", text="Tubería Crítica")
        self.tabla.heading("sobrecargadas", text="Sobrecargadas (demanda > Qmax)")
        self.tabla.heading("q_ptar", text="Q Pico PTAR (m³/s)")
        self.tabla.heading("vol_ptar", text="Vol. PTAR (m³)")
        self.tabla.heading("rebose", text="Rebosado (m³)")

        for col, ancho in [
            ("escenario", 170),
            ("uso_max", 95),
            ("critica", 105),
            ("sobrecargadas", 135),
            ("q_ptar", 125),
            ("vol_ptar", 115),
            ("rebose", 115),
        ]:
            self.tabla.column(col, width=ancho, anchor=tk.CENTER if col != "escenario" else tk.W)

        scroll = ttk.Scrollbar(marco, orient=tk.VERTICAL, command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scroll.set)
        self.tabla.pack(side=tk.LEFT, fill=tk.X, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.tabla.bind("<<TreeviewSelect>>", self._on_tabla_select)

    #incrusta una figura de Matplotlib con su barra de zoom y navegacion dentro de un contenedor Tkinter
    def _crear_figura(self, contenedor: tk.Misc) -> tuple[Figure, Any, FigureCanvasTkAgg]:
        figura = Figure(figsize=(6.6, 3.4), dpi=100)
        ejes = figura.add_subplot(111)
        lienzo = FigureCanvasTkAgg(figura, master=contenedor)
        barra = NavigationToolbar2Tk(lienzo, contenedor, pack_toolbar=False)
        barra.update()
        barra.pack(side=tk.BOTTOM, fill=tk.X)
        lienzo.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        return figura, ejes, lienzo

    #construye la sub-pestana 1 para graficar caudal, utilizacion o volumen acumulado de una tuberia
    def _construir_tab_tuberia(self) -> None:
        pestana = ttk.Frame(self._notebook, padding=6)
        self._notebook.add(pestana, text="Evolución por Tubería")

        controles = ttk.Frame(pestana)
        controles.pack(fill=tk.X, pady=(0, 4))

        ttk.Label(controles, text="Escenario:").pack(side=tk.LEFT)
        self._combo_escenario = ttk.Combobox(
            controles, textvariable=self._var_escenario, state="readonly", width=26
        )
        self._combo_escenario.pack(side=tk.LEFT, padx=(4, 10))
        self._combo_escenario.bind("<<ComboboxSelected>>", lambda _e: self._on_escenario_cambia())

        ttk.Label(controles, text="Tubería:").pack(side=tk.LEFT)
        self._combo_tuberia = ttk.Combobox(
            controles, textvariable=self._var_tuberia, state="readonly", width=7
        )
        self._combo_tuberia.pack(side=tk.LEFT, padx=(4, 4))
        self._combo_tuberia.bind("<<ComboboxSelected>>", lambda _e: self._on_tuberia_cambia())
        ttk.Button(
            controles,
            text="Tubería más crítica",
            command=self._seleccionar_tuberia_critica,
        ).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(controles, text="Métrica:").pack(side=tk.LEFT)
        self._combo_metrica = ttk.Combobox(
            controles,
            textvariable=self._var_metrica,
            values=(MODO_CAUDAL, MODO_UTILIZACION, MODO_VOLUMEN),
            state="readonly",
            width=36,
        )
        self._combo_metrica.pack(side=tk.LEFT, padx=(4, 12))
        self._combo_metrica.bind("<<ComboboxSelected>>", lambda _e: self._dibujar_tuberia())

        ttk.Checkbutton(
            controles,
            text="Mostrar caudal demandado",
            variable=self._var_demanda,
            command=self._dibujar_tuberia,
        ).pack(side=tk.LEFT)

        self._lbl_resumen_tuberia = ttk.Label(pestana, text="Sin datos.", justify=tk.LEFT)
        self._lbl_resumen_tuberia.pack(side=tk.BOTTOM, fill=tk.X, pady=(4, 0))

        marco_figura = ttk.Frame(pestana)
        marco_figura.pack(fill=tk.BOTH, expand=True)
        self._fig_tuberia, self._ax_tuberia, self._canvas_tuberia = self._crear_figura(marco_figura)

    #construye la sub-pestana 2 para superponer las curvas temporales de todos los escenarios
    def _construir_tab_comparativa(self) -> None:
        pestana = ttk.Frame(self._notebook, padding=6)
        self._notebook.add(pestana, text="Comparativa entre Escenarios")

        controles = ttk.Frame(pestana)
        controles.pack(fill=tk.X, pady=(0, 4))

        ttk.Label(controles, text="Métrica:").pack(side=tk.LEFT)
        self._combo_metrica_comp = ttk.Combobox(
            controles,
            textvariable=self._var_metrica_comp,
            values=(COMP_PTAR, COMP_REBOSE, COMP_SOBRECARGA, COMP_TUBERIA),
            state="readonly",
            width=48,
        )
        self._combo_metrica_comp.pack(side=tk.LEFT, padx=(4, 0))
        self._combo_metrica_comp.bind("<<ComboboxSelected>>", lambda _e: self._dibujar_comparativa())

        marco_figura = ttk.Frame(pestana)
        marco_figura.pack(fill=tk.BOTH, expand=True)
        self._fig_comparativa, self._ax_comparativa, self._canvas_comparativa = self._crear_figura(marco_figura)

    #construye la sub-pestana 3 con el visor de solo lectura del reporte textual
    def _construir_tab_reporte(self) -> None:
        pestana = ttk.Frame(self._notebook, padding=6)
        self._notebook.add(pestana, text="Vista previa del reporte (.txt)")

        marco = ttk.Frame(pestana)
        marco.pack(fill=tk.BOTH, expand=True)

        self.texto = tk.Text(marco, wrap=tk.NONE, font=("Consolas", 9))
        scroll_y = ttk.Scrollbar(marco, orient=tk.VERTICAL, command=self.texto.yview)
        scroll_x = ttk.Scrollbar(marco, orient=tk.HORIZONTAL, command=self.texto.xview)
        self.texto.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.texto.pack(fill=tk.BOTH, expand=True)
        self.texto.configure(state=tk.DISABLED)

    #registra el escenario recien simulado en la pestana principal para poder graficarlo de inmediato
    def registrar_escenario_actual(self, resumen: ResumenEscenario) -> None:
        self._resumenes[resumen.escenario_id] = resumen
        if resumen.escenario_id not in self._ids_orden:
            self._ids_orden.append(resumen.escenario_id)

        self._var_escenario.set(self._etiqueta_escenario(resumen.escenario_id))
        self._refrescar_controles(seleccionar_tuberia=resumen.tuberia_mas_critica)

        #si aun no hay un reporte comparativo completo, muestra el reporte individual de este escenario
        if not self._reporte_es_comparativo:
            self._ultimo_reporte = generar_reporte_escenario(resumen)
            self._mostrar_texto(self._ultimo_reporte)

        self._dibujar_tuberia()
        self._dibujar_comparativa()

    #dispara la simulacion de todos los escenarios, ordena resultados y actualiza tabla, reporte y graficas
    def ejecutar_comparacion(self) -> None:
        try:
            resumenes = self._on_comparar_todos()
        except ValueError as exc:
            messagebox.showerror("Comparación", str(exc))
            return
        if not resumenes:
            messagebox.showinfo("Comparación", "No hay escenarios cargados para comparar.")
            return

        #ordena los escenarios de mayor a menor exigencia usando nuestro MergeSort propio
        ordenados = comparar_escenarios(resumenes)
        self._resumenes = {r.escenario_id: r for r in ordenados}
        self._ids_orden = [r.escenario_id for r in ordenados]
        self._poblar_tabla(ordenados)

        self._var_escenario.set(self._etiqueta_escenario(self._ids_orden[0]))
        self._refrescar_controles(seleccionar_tuberia=ordenados[0].tuberia_mas_critica)

        #arma el reporte consolidado combinando la tabla comparativa y el detalle de cada escenario
        bloques = [generar_reporte_comparativo(ordenados), ""]
        for r in ordenados:
            bloques.append(generar_reporte_escenario(r, top_n=10))
            bloques.append("")
        self._ultimo_reporte = "\n".join(bloques)
        self._mostrar_texto(self._ultimo_reporte)
        self._reporte_es_comparativo = True

        self._dibujar_tuberia()
        self._dibujar_comparativa()

    #limpia la tabla comparativa y la rellena con una fila por cada escenario ordenado
    def _poblar_tabla(self, resumenes: list[ResumenEscenario]) -> None:
        self.tabla.delete(*self.tabla.get_children())
        for r in resumenes:
            self.tabla.insert(
                "",
                tk.END,
                iid=r.escenario_id,
                values=(
                    r.nombre_escenario,
                    f"{r.utilizacion_max_global_pct:.2f}%",
                    r.tuberia_mas_critica,
                    r.cantidad_tuberias_sobrecargadas,
                    f"{r.caudal_pico_ptar_m3s:.4f}",
                    f"{r.volumen_descargado_ptar_m3:.2f}",
                    f"{r.volumen_rebosado_m3:.2f}",
                ),
            )
        if resumenes:
            primero = resumenes[0].escenario_id
            self.tabla.selection_set(primero)
            self.tabla.focus(primero)

    #formatea la etiqueta visible de un escenario en el combo combinando su id y nombre
    def _etiqueta_escenario(self, escenario_id: str) -> str:
        resumen = self._resumenes.get(escenario_id)
        if resumen is None:
            return escenario_id
        return f"{escenario_id} — {resumen.nombre_escenario}"

    #extrae el id del escenario actualmente seleccionado en el combobox
    def _id_escenario_actual(self) -> str | None:
        texto = self._var_escenario.get()
        if " — " in texto:
            return texto.split(" — ", 1)[0]
        if texto in self._resumenes:
            return texto
        return self._ids_orden[0] if self._ids_orden else None

    #retorna el objeto ResumenEscenario que corresponde al escenario elegido actualmente
    def _resumen_actual(self) -> ResumenEscenario | None:
        escenario_id = self._id_escenario_actual()
        if escenario_id is None:
            return None
        return self._resumenes.get(escenario_id)

    #actualiza las opciones de los combos de escenario y tuberia manteniendo una seleccion valida
    def _refrescar_controles(self, seleccionar_tuberia: str | None = None) -> None:
        etiquetas = [self._etiqueta_escenario(eid) for eid in self._ids_orden]
        self._combo_escenario["values"] = etiquetas

        resumen = self._resumen_actual()
        if resumen is None:
            self._combo_tuberia["values"] = ()
            self._var_tuberia.set("")
            return

        tuberias = sorted(resumen.series_tuberias.keys(), key=_clave_natural)
        self._combo_tuberia["values"] = tuberias
        candidata = seleccionar_tuberia or self._var_tuberia.get()
        if candidata not in tuberias:
            candidata = (
                resumen.tuberia_mas_critica
                if resumen.tuberia_mas_critica in tuberias
                else (tuberias[0] if tuberias else "")
            )
        self._var_tuberia.set(candidata)

    #al hacer clic en una fila de la tabla, sincroniza el escenario elegido y redibuja las graficas
    def _on_tabla_select(self, _event: tk.Event) -> None:
        seleccion = self.tabla.selection()
        if not seleccion:
            return
        escenario_id = seleccion[0]
        if escenario_id not in self._resumenes:
            return
        self._var_escenario.set(self._etiqueta_escenario(escenario_id))
        self._refrescar_controles()
        self._dibujar_tuberia()
        self._dibujar_comparativa()

    #responde al cambio del combobox de escenario refrescando tuberias y redibujando graficas
    def _on_escenario_cambia(self) -> None:
        self._refrescar_controles()
        self._dibujar_tuberia()
        self._dibujar_comparativa()

    #responde al cambio de tuberia y tambien redibuja la comparativa si esta mostrando esa tuberia
    def _on_tuberia_cambia(self) -> None:
        self._dibujar_tuberia()
        if self._var_metrica_comp.get() == COMP_TUBERIA:
            self._dibujar_comparativa()

    #selecciona automaticamente en el combo la tuberia mas critica del escenario activo
    def _seleccionar_tuberia_critica(self) -> None:
        resumen = self._resumen_actual()
        if resumen is None or resumen.tuberia_mas_critica not in resumen.series_tuberias:
            return
        self._var_tuberia.set(resumen.tuberia_mas_critica)
        self._on_tuberia_cambia()

    #muestra un texto centrado cuando todavia no hay datos para graficar en los ejes
    @staticmethod
    def _dibujar_placeholder(ejes: Any, mensaje: str) -> None:
        ejes.set_axis_off()
        ejes.text(
            0.5, 0.5, mensaje,
            ha="center", va="center", transform=ejes.transAxes,
            color="#666666", fontsize=10, wrap=True,
        )

    #extrae de forma segura una lista de valores desde el diccionario de series de una tuberia
    def _datos_serie(self, serie: dict[str, object], clave: str) -> list[Any]:
        datos = serie.get(clave)
        return list(datos) if isinstance(datos, list) else []

    #renderiza la grafica de evolucion temporal de la tuberia seleccionada y su linea resumen inferior
    def _dibujar_tuberia(self) -> None:
        figura = self._fig_tuberia
        ejes = self._ax_tuberia
        lienzo = self._canvas_tuberia
        if figura is None or ejes is None or lienzo is None:
            return

        ejes.clear()
        resumen = self._resumen_actual()
        tuberia_id = self._var_tuberia.get()

        if resumen is None or not resumen.tiempos_min:
            self._dibujar_placeholder(ejes, "Ejecute una simulación para ver la evolución por tubería.")
            lienzo.draw_idle()
            self._lbl_resumen_tuberia.configure(text="Sin datos para la tubería seleccionada.")
            return

        serie = resumen.series_tuberias.get(tuberia_id)
        if serie is None:
            self._dibujar_placeholder(ejes, f"La tubería {tuberia_id} no tiene serie temporal en este escenario.")
            lienzo.draw_idle()
            self._lbl_resumen_tuberia.configure(text="Sin datos para la tubería seleccionada.")
            return

        #extrae los tiempos alineados al cierre de intervalo y las series de la tuberia
        ejes.set_axis_on()
        tiempos = list(resumen.tiempos_min)
        x_fin = _tiempos_fin_intervalo(tiempos, resumen.duracion_simulada_min)
        q_trans = [float(v) for v in self._datos_serie(serie, "q_trans")]
        q_dem = [float(v) for v in self._datos_serie(serie, "q_dem")]
        utilizacion = [float(v) for v in self._datos_serie(serie, "utilizacion")]
        volumen = [float(v) for v in self._datos_serie(serie, "vol_acum")]
        sobrecarga = [bool(v) for v in self._datos_serie(serie, "sobrecarga")]
        qmax = float(serie.get("qmax", 0.0))

        #grafica segun la metrica elegida: utilizacion con bandas, volumen acumulado o caudal vs Qmax
        modo = self._var_metrica.get()
        if modo == MODO_UTILIZACION:
            for limite_inferior, limite_superior, color in BANDAS_UTILIZACION:
                ejes.axhspan(limite_inferior, min(limite_superior, 105.0), color=color, alpha=0.12, lw=0)
            ejes.plot(x_fin, utilizacion, color="#34495E", linewidth=1.8, label="Utilización")
            self._marcar_sobrecarga(ejes, x_fin, utilizacion, sobrecarga)
            ejes.set_ylim(0.0, 105.0)
            ejes.set_ylabel("Utilización (%)")
            ejes.set_title(f"{tuberia_id} — Utilización (%) vs. Tiempo (min)", fontsize=10)
            ejes.legend(loc="lower right", fontsize=8)
        elif modo == MODO_VOLUMEN:
            x_vol, y_vol = _serie_acumulada_con_origen(
                tiempos, volumen, resumen.duracion_simulada_min
            )
            ejes.plot(x_vol, y_vol, color="#2A9D8F", linewidth=2.0, label="Volumen acumulado")
            ejes.fill_between(x_vol, y_vol, color="#2A9D8F", alpha=0.18)
            ejes.set_ylabel("Volumen acumulado (m³)")
            ejes.set_title(f"{tuberia_id} — Volumen acumulado transportado vs. Tiempo (min)", fontsize=10)
        else:
            ejes.plot(x_fin, q_trans, color="#0077B6", linewidth=1.8, label="Q transportado")
            ejes.fill_between(x_fin, q_trans, color="#0077B6", alpha=0.15)
            ejes.axhline(
                qmax, color="#E74C3C", linestyle="--", linewidth=1.2,
                label=f"Qmax = {qmax:.4f} m³/s",
            )
            if self._var_demanda.get():
                ejes.plot(x_fin, q_dem, color="#F39C12", linewidth=1.0, label="Q demandado")
            self._marcar_sobrecarga(ejes, x_fin, q_trans, sobrecarga)
            ejes.set_ylabel("Caudal (m³/s)")
            ejes.set_title(f"{tuberia_id} — Caudal transportado vs. Tiempo (min)", fontsize=10)
            ejes.legend(loc="upper right", fontsize=8)

        ejes.set_xlabel("Tiempo (min)")
        ejes.grid(True, alpha=0.25)
        ejes.xaxis.set_major_locator(MaxNLocator(integer=True))
        figura.subplots_adjust(left=0.10, right=0.98, top=0.90, bottom=0.16)
        lienzo.draw_idle()

        #calcula y muestra en la barra inferior primera llegada, pico, volumen total y pasos en sobrecarga
        pico = max(q_trans) if q_trans else 0.0
        indice_pico = q_trans.index(pico) if q_trans else 0
        minuto_pico = x_fin[indice_pico] if x_fin else 0
        primera_llegada = next(
            (x_fin[i] for i, caudal in enumerate(q_trans) if caudal > 0.0),
            None,
        )
        texto_primera = f"min {primera_llegada}" if primera_llegada is not None else "sin flujo"
        pasos_sobrecarga = sum(1 for valor in sobrecarga if valor)
        volumen_total = volumen[-1] if volumen else 0.0
        self._lbl_resumen_tuberia.configure(
            text=(
                f"Primera llegada: {texto_primera}"
                f"   |   Q pico transportado: {pico:.4f} m³/s (min {minuto_pico})"
                f"   |   Volumen total transportado: {volumen_total:.1f} m³"
                f"   |   Pasos en sobrecarga: {pasos_sobrecarga}"
            )
        )

    #dibuja puntos vino tinto sobre los instantes donde la tuberia estuvo en sobrecarga
    @staticmethod
    def _marcar_sobrecarga(
        ejes: Any,
        tiempos: list[int],
        valores: list[float],
        sobrecarga: list[bool],
    ) -> None:
        xs = [t for t, marcado in zip(tiempos, sobrecarga) if marcado]
        ys = [v for v, marcado in zip(valores, sobrecarga) if marcado]
        if xs:
            ejes.scatter(
                xs, ys, color=COLOR_CAPACIDAD_EXCEDIDA, s=22, zorder=6,
                label="Sobrecarga",
            )

    #renderiza la grafica comparativa superponiendo la curva de cada escenario cargado
    def _dibujar_comparativa(self) -> None:
        figura = self._fig_comparativa
        ejes = self._ax_comparativa
        lienzo = self._canvas_comparativa
        if figura is None or ejes is None or lienzo is None:
            return

        ejes.clear()
        if not self._resumenes:
            self._dibujar_placeholder(ejes, "Ejecute la comparación para superponer los escenarios.")
            lienzo.draw_idle()
            return

        #define etiqueta del eje Y y titulo segun la metrica comparativa elegida
        metrica = self._var_metrica_comp.get()
        if metrica == COMP_REBOSE:
            ylabel = "Volumen rebosado (m³)"
            titulo = "Volumen rebosado acumulado vs. Tiempo (min)"
        elif metrica == COMP_SOBRECARGA:
            ylabel = "Tuberías en sobrecarga"
            titulo = "Tuberías en sobrecarga vs. Tiempo (min)"
        elif metrica == COMP_TUBERIA:
            ylabel = "Caudal transportado (m³/s)"
            titulo = f"{self._var_tuberia.get()} — Caudal transportado por escenario vs. Tiempo (min)"
        else:
            ylabel = "Caudal (m³/s)"
            titulo = "Descarga PTAR Punta Canoa vs. Tiempo (min)"

        #recorre cada escenario y traza su curva temporal con eje X alineado al cierre de intervalo
        trazado = False
        for escenario_id in self._ids_orden:
            resumen = self._resumenes[escenario_id]
            if not resumen.tiempos_min:
                continue

            if metrica == COMP_REBOSE:
                valores = resumen.serie_rebose_acum
            elif metrica == COMP_SOBRECARGA:
                valores = resumen.serie_sobrecargadas
            elif metrica == COMP_TUBERIA:
                serie = resumen.series_tuberias.get(self._var_tuberia.get())
                if serie is None:
                    continue
                valores = self._datos_serie(serie, "q_trans")
            else:
                valores = resumen.serie_q_ptar

            if len(valores) != len(resumen.tiempos_min):
                continue
            #el rebose acumulado parte de 0, 0.0; las demas metricas usan directamente t_fin
            if metrica == COMP_REBOSE:
                x_plot, y_plot = _serie_acumulada_con_origen(
                    resumen.tiempos_min,
                    [float(v) for v in valores],
                    resumen.duracion_simulada_min,
                )
            else:
                x_plot = _tiempos_fin_intervalo(
                    resumen.tiempos_min,
                    resumen.duracion_simulada_min,
                )
                y_plot = [float(v) for v in valores]
            ejes.plot(
                x_plot,
                y_plot,
                linewidth=1.8,
                label=resumen.nombre_escenario,
            )
            trazado = True

        if not trazado:
            self._dibujar_placeholder(ejes, "No hay series temporales para la métrica seleccionada.")
            lienzo.draw_idle()
            return

        ejes.set_axis_on()
        ejes.set_xlabel("Tiempo (min)")
        ejes.set_ylabel(ylabel)
        ejes.set_title(titulo, fontsize=10)
        ejes.grid(True, alpha=0.25)
        ejes.xaxis.set_major_locator(MaxNLocator(integer=True))
        ejes.legend(fontsize=8, loc="best")
        figura.subplots_adjust(left=0.10, right=0.98, top=0.90, bottom=0.16)
        lienzo.draw_idle()

    #reemplaza el contenido del cuadro de texto de la vista previa del reporte manteniendolo solo lectura
    def _mostrar_texto(self, contenido: str) -> None:
        self.texto.configure(state=tk.NORMAL)
        self.texto.delete("1.0", tk.END)
        self.texto.insert("1.0", contenido)
        self.texto.configure(state=tk.DISABLED)

    #abre el dialogo de guardado y exporta el ultimo reporte generado a un archivo .txt
    def _exportar_reporte(self) -> None:
        if not self._ultimo_reporte:
            messagebox.showwarning("Exportar", "Primero ejecuta la comparación para generar el reporte.")
            return
        ruta = filedialog.asksaveasfilename(
            title="Guardar reporte de simulación",
            defaultextension=".txt",
            filetypes=[("Archivo de texto", "*.txt"), ("Todos los archivos", "*.*")],
            initialfile="reporte_ciudad_bicentenario.txt",
        )
        if not ruta:
            return
        exportar_reporte_archivo(self._ultimo_reporte, Path(ruta))
        messagebox.showinfo("Exportar", f"Reporte guardado en:\n{ruta}")

    #identifica la sub-pestana activa y exporta su figura de Matplotlib como imagen .png
    def _exportar_grafica(self) -> None:
        indice = self._notebook.index(self._notebook.select())
        if indice == 0:
            figura = self._fig_tuberia
            nombre = "evolucion_tuberia.png"
        elif indice == 1:
            figura = self._fig_comparativa
            nombre = "comparativa_escenarios.png"
        else:
            messagebox.showinfo("Exportar gráfica", "Selecciona una sub-pestaña con gráfica.")
            return

        if figura is None:
            messagebox.showwarning("Exportar gráfica", "Todavía no hay una gráfica generada.")
            return

        ruta = filedialog.asksaveasfilename(
            title="Guardar gráfica",
            defaultextension=".png",
            filetypes=[("Imagen PNG", "*.png")],
            initialfile=nombre,
        )
        if not ruta:
            return
        figura.savefig(ruta, dpi=150, bbox_inches="tight")
        messagebox.showinfo("Exportar", f"Gráfica guardada en:\n{ruta}")
