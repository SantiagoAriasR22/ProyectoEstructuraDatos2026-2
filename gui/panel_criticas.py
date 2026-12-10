#panel lateral derecho con el resumen del instante, el inspector de tuberia y el ranking de criticas

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from config import obtener_color_y_estado
from modelos.estado_simulacion import EstadoInstante
from modelos.tuberia import Tuberia
from servicios.reportes import identificar_tuberias_criticas


#muestra los indicadores del paso actual, el detalle de la tuberia elegida y la tabla de tuberias criticas
class PanelCriticas(ttk.Frame):

    #arma las tres secciones del panel derecho y guarda el callback de seleccion de tuberia
    def __init__(
        self,
        parent: tk.Misc,
        on_seleccionar_tuberia: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(parent, padding=6)
        self._on_seleccionar_tuberia = on_seleccionar_tuberia

        #seccion 1: resumen general de caudales, volumenes y balance de masa del instante actual
        marco_resumen = ttk.LabelFrame(self, text="Resumen del Escenario / Instante", padding=8)
        marco_resumen.pack(fill=tk.X, pady=(0, 8))

        self._lbl_resumen = ttk.Label(
            marco_resumen,
            text="Ejecuta una simulación para ver resultados.",
            justify=tk.LEFT,
            font=("Segoe UI", 9),
        )
        self._lbl_resumen.pack(fill=tk.X)

        #etiqueta aparte para mostrar el error de conservacion de masa y resaltarlo en rojo si supera la tolerancia
        self._lbl_masa = ttk.Label(
            marco_resumen,
            text="",
            justify=tk.LEFT,
            font=("Segoe UI", 9),
        )
        self._lbl_masa.pack(fill=tk.X)

        #seccion 2: inspector con los datos geometricos e hidraulicos de la tuberia seleccionada
        marco_inspector = ttk.LabelFrame(self, text="Tubería Seleccionada (clic en grafo o tabla)", padding=8)
        marco_inspector.pack(fill=tk.X, pady=(0, 8))

        self._lbl_tuberia = ttk.Label(
            marco_inspector,
            text="Ninguna tubería seleccionada.",
            justify=tk.LEFT,
            font=("Segoe UI", 9),
        )
        self._lbl_tuberia.pack(fill=tk.X)

        #seccion 3: tabla Treeview ordenada por mayor utilizacion con el top de tuberias criticas
        marco_tabla = ttk.LabelFrame(self, text="Tuberías Críticas (Top por utilización)", padding=6)
        marco_tabla.pack(fill=tk.BOTH, expand=True)

        columnas = ("id", "uso", "trans", "dem", "qmax", "estado")
        self.tabla = ttk.Treeview(marco_tabla, columns=columnas, show="headings", height=12)
        self.tabla.heading("id", text="ID")
        self.tabla.heading("uso", text="Uso %")
        self.tabla.heading("trans", text="Q trans.")
        self.tabla.heading("dem", text="Q dem.")
        self.tabla.heading("qmax", text="Qmax")
        self.tabla.heading("estado", text="Estado")

        #ajusta el ancho y alineacion de cada columna de la tabla
        self.tabla.column("id", width=48, anchor=tk.CENTER)
        self.tabla.column("uso", width=62, anchor=tk.E)
        self.tabla.column("trans", width=66, anchor=tk.E)
        self.tabla.column("dem", width=66, anchor=tk.E)
        self.tabla.column("qmax", width=58, anchor=tk.E)
        self.tabla.column("estado", width=128, anchor=tk.W)

        #agrega barra de desplazamiento vertical y conecta el evento de clic sobre una fila
        scroll = ttk.Scrollbar(marco_tabla, orient=tk.VERTICAL, command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=scroll.set)
        self.tabla.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.tabla.bind("<<TreeviewSelect>>", self._on_select_fila)

    #actualiza el resumen numerico, el error de masa y la tabla de criticas con la foto del instante
    def actualizar_instante(
        self,
        estado: EstadoInstante,
        nombre_escenario: str,
        masa_ok: bool | None = None,
    ) -> None:
        sobrecargadas = sum(1 for e in estado.estados_tuberias.values() if e.en_sobrecarga)
        #suma todos los destinos del agua en el sistema para calcular el error instantaneo de masa
        total_sistema = (
            estado.volumen_descargado_acumulado_m3
            + estado.volumen_en_transito_m3
            + estado.volumen_almacenado_total_m3
            + estado.volumen_empozado_m3
            + estado.volumen_rebosado_m3
        )
        error_actual = abs(estado.volumen_ingresado_acumulado_m3 - total_sistema)
        #muestra rango de minutos si el intervalo dura mas de 1 min, o el minuto final si es paso de 1 min
        texto_tiempo = (
            f"{estado.tiempo_min}–{estado.tiempo_fin_min} min"
            if estado.dt_min > 1
            else f"{estado.tiempo_fin_min} min"
        )
        self._lbl_resumen.configure(
            text=(
                f"Escenario: {nombre_escenario}\n"
                f"Tiempo: {texto_tiempo}  |  Lluvia: {estado.intensidad_mm_h:.1f} mm/h\n"
                f"Descarga PTAR Punta Canoa: {estado.caudal_descarga_ptar_m3s:.4f} m³/s\n"
                f"Vol. Ingresado: {estado.volumen_ingresado_acumulado_m3:.1f} m³  |  "
                f"PTAR: {estado.volumen_descargado_acumulado_m3:.1f} m³\n"
                f"Vol. Almacenado en pozos: {estado.volumen_almacenado_total_m3:.1f} m³  |  "
                f"Empozado (retornable): {estado.volumen_empozado_m3:.1f} m³\n"
                f"Rebosado externo: {estado.volumen_rebosado_m3:.1f} m³\n"
                f"Tuberías en sobrecarga (demanda > Qmax): {sobrecargadas}"
            )
        )
        #deja el texto en color normal si el error esta dentro de la tolerancia y en rojo si la supera
        color_masa = "" if error_actual <= 1e-6 else "#C0392B"
        self._lbl_masa.configure(
            text=f"Conservación masa: error {error_actual:.2e} m³",
            foreground=color_masa,
        )

        #limpia la tabla y vuelve a llenarla con el top 15 ordenado mediante nuestro MergeSort propio
        self.tabla.delete(*self.tabla.get_children())
        criticas = identificar_tuberias_criticas(estado, top_n=15)
        for est in criticas:
            _, desc_estado = obtener_color_y_estado(est.utilizacion_pct, est.en_sobrecarga)
            self.tabla.insert(
                "",
                tk.END,
                iid=est.tuberia_id,
                values=(
                    est.tuberia_id,
                    f"{est.utilizacion_pct:.1f}%",
                    f"{est.caudal_m3s:.4f}",
                    f"{est.caudal_demanda_m3s:.4f}",
                    f"{est.capacidad_max_m3s:.2f}",
                    desc_estado,
                ),
            )

    #muestra en el inspector las propiedades fisicas y el estado hidraulico actual de la tuberia elegida
    def mostrar_tuberia(self, tuberia: Tuberia | None, estado: EstadoInstante | None) -> None:
        if tuberia is None:
            self._lbl_tuberia.configure(text="Ninguna tubería seleccionada.")
            return

        #si ya existe un estado simulado para esa tuberia, arma el detalle de caudales, exceso y transito
        linea_estado = "Estado actual: sin simulación ejecutada."
        if estado is not None and tuberia.id in estado.estados_tuberias:
            est = estado.estados_tuberias[tuberia.id]
            _, desc = obtener_color_y_estado(est.utilizacion_pct, est.en_sobrecarga)
            estado_texto = "SOBRECARGADA (demanda > Qmax)" if est.en_sobrecarga else "Normal"
            linea_estado = (
                f"Q transportado: {est.caudal_m3s:.4f} m³/s  |  Uso: {est.utilizacion_pct:.1f}% ({desc})\n"
                f"Q demandado: {est.caudal_demanda_m3s:.4f} m³/s  |  "
                f"Exceso: {est.exceso_m3s:.4f} m³/s\n"
                f"Estado: {estado_texto}\n"
                f"En tránsito: {est.volumen_en_transito_m3:.1f} m³"
            )

        #agrega el agua acumulada en el pozo origen y su empozado superficial para este minuto
        linea_pozo = ""
        if estado is not None:
            vol_pozo = estado.almacenado_por_nodo_m3.get(tuberia.origen, 0.0)
            vol_empozado = estado.empozado_por_nodo_m3.get(tuberia.origen, 0.0)
            linea_pozo = f"\nPozo origen ({tuberia.origen}): {vol_pozo:.1f} m³ en pozo | {vol_empozado:.1f} m³ empozado"

        self._lbl_tuberia.configure(
            text=(
                f"ID: {tuberia.id}   ({tuberia.origen} → {tuberia.destino})\n"
                f"Longitud: {tuberia.longitud_m:.1f} m  |  Diámetro: {tuberia.diametro_m:.2f} m\n"
                f"Pendiente: {tuberia.pendiente:.4f} m/m  |  Manning n: {tuberia.rugosidad_manning:.3f}\n"
                f"Capacidad máxima (Qmax): {tuberia.capacidad_max_m3s:.4f} m³/s\n"
                f"{linea_estado}{linea_pozo}"
            )
        )

    #cuando el usuario hace clic en una fila de la tabla, avisa a la ventana principal que tuberia se eligio
    def _on_select_fila(self, _event: tk.Event) -> None:
        seleccion = self.tabla.selection()
        if seleccion and self._on_seleccionar_tuberia is not None:
            self._on_seleccionar_tuberia(seleccion[0])
