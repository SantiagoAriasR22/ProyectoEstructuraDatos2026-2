"""Panel de comparación entre escenarios de precipitación y exportación de reportes (RF11, RF12)."""

from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable

from servicios.reportes import (
    ResumenEscenario,
    comparar_escenarios,
    exportar_reporte_archivo,
    generar_reporte_comparativo,
    generar_reporte_escenario,
)


class PanelComparacion(ttk.Frame):
    """Permite ejecutar todos los escenarios, compararlos y exportar reportes a disco."""

    def __init__(
        self,
        parent: tk.Misc,
        on_comparar_todos: Callable[[], list[ResumenEscenario]],
    ) -> None:
        super().__init__(parent, padding=10)
        self._on_comparar_todos = on_comparar_todos
        self._ultimo_reporte: str = ""

        barra = ttk.Frame(self)
        barra.pack(fill=tk.X, pady=(0, 8))

        ttk.Button(
            barra,
            text="Ejecutar y Comparar Todos los Escenarios",
            command=self.ejecutar_comparacion,
        ).pack(side=tk.LEFT, padx=(0, 8))

        ttk.Button(
            barra,
            text="Exportar Reporte (.txt)",
            command=self._exportar_reporte,
        ).pack(side=tk.LEFT)

        # Tabla comparativa
        columnas = ("escenario", "uso_max", "critica", "sobrecargadas", "q_ptar", "vol_ptar", "rebose")
        self.tabla = ttk.Treeview(self, columns=columnas, show="headings", height=6)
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

        self.tabla.pack(fill=tk.X, pady=(0, 10))

        # Vista previa del reporte completo (RF12)
        marco_txt = ttk.LabelFrame(self, text="Vista previa del reporte (RF12)", padding=6)
        marco_txt.pack(fill=tk.BOTH, expand=True)

        self.texto = tk.Text(marco_txt, wrap=tk.NONE, font=("Consolas", 9))
        scroll_y = ttk.Scrollbar(marco_txt, orient=tk.VERTICAL, command=self.texto.yview)
        scroll_x = ttk.Scrollbar(marco_txt, orient=tk.HORIZONTAL, command=self.texto.xview)
        self.texto.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.texto.pack(fill=tk.BOTH, expand=True)

    def ejecutar_comparacion(self) -> None:
        resumenes = self._on_comparar_todos()
        if not resumenes:
            messagebox.showinfo("Comparación", "No hay escenarios cargados para comparar.")
            return

        ordenados = comparar_escenarios(resumenes)
        self.tabla.delete(*self.tabla.get_children())
        for r in ordenados:
            self.tabla.insert(
                "",
                tk.END,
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

        bloques = [generar_reporte_comparativo(ordenados), ""]
        for r in ordenados:
            bloques.append(generar_reporte_escenario(r, top_n=10))
            bloques.append("")

        self._ultimo_reporte = "\n".join(bloques)
        self.texto.delete("1.0", tk.END)
        self.texto.insert("1.0", self._ultimo_reporte)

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
