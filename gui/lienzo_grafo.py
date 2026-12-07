"""Lienzo interactivo para visualizar el grafo dirigido y su escala de colores (RF03, RF07)."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk
from typing import Callable

from config import (
    COLOR_CAPACIDAD_EXCEDIDA,
    ESCALA_COLORES,
    ESTADO_CAPACIDAD_EXCEDIDA,
    obtener_color_y_estado,
)
from estructuras.grafo import GrafoDirigido
from modelos.estado_simulacion import EstadoInstante
from modelos.nodo_red import NodoRed, TipoNodo
from modelos.tuberia import Tuberia


class LienzoGrafo(ttk.Frame):
    """Dibuja nodos y tuberías dirigidas con colores dinámicos según porcentaje de utilización."""

    RADIO_NODO = 14

    def __init__(
        self,
        parent: tk.Misc,
        on_seleccionar_tuberia: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_seleccionar_tuberia = on_seleccionar_tuberia
        self._grafo: GrafoDirigido | None = None
        self._estado_actual: EstadoInstante | None = None
        self._tuberia_seleccionada: str | None = None
        self._nodos_resaltados: set[str] = set()
        self._posiciones_norm: dict[str, tuple[float, float]] = {}

        self.canvas = tk.Canvas(self, bg="#FAFAFA", highlightthickness=1, highlightbackground="#CCCCCC")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda _e: self.redibujar())

        self._construir_leyenda()

    def _construir_leyenda(self) -> None:
        barra = ttk.Frame(self, padding=(6, 4))
        barra.pack(fill=tk.X)

        ttk.Label(barra, text="Utilización:", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=(0, 6))
        etiquetas = [
            ("0–25%", ESCALA_COLORES[0][2]),
            (">25–50%", ESCALA_COLORES[1][2]),
            (">50–75%", ESCALA_COLORES[2][2]),
            (">75–100%", ESCALA_COLORES[3][2]),
            (">100% Excedida", COLOR_CAPACIDAD_EXCEDIDA),
        ]
        for texto, color in etiquetas:
            cuadro = tk.Canvas(barra, width=14, height=14, highlightthickness=1, highlightbackground="#555")
            cuadro.create_rectangle(0, 0, 14, 14, fill=color, outline="")
            cuadro.pack(side=tk.LEFT, padx=(4, 2))
            ttk.Label(barra, text=texto, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Separator(barra, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=6)
        for texto, color in [("Fuente (S)", "#2980B9"), ("Pozo", "#ECF0F1"), ("PTAR (T)", "#8E44AD")]:
            cuadro = tk.Canvas(barra, width=14, height=14, highlightthickness=1, highlightbackground="#333")
            cuadro.create_oval(2, 2, 12, 12, fill=color, outline="#333")
            cuadro.pack(side=tk.LEFT, padx=(4, 2))
            ttk.Label(barra, text=texto, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=(0, 4))

    def cargar_grafo(self, grafo: GrafoDirigido) -> None:
        """Asigna un nuevo grafo y calcula coordenadas normalizadas en [0, 1]."""
        self._grafo = grafo
        self._estado_actual = None
        self._tuberia_seleccionada = None
        self._nodos_resaltados.clear()
        self._calcular_posiciones()
        self.redibujar()

    def actualizar_estado(self, estado: EstadoInstante | None) -> None:
        self._estado_actual = estado
        self.redibujar()

    def seleccionar_tuberia(self, tuberia_id: str | None) -> None:
        self._tuberia_seleccionada = tuberia_id
        self.redibujar()

    def resaltar_nodos(self, nodos_ids: list[str]) -> None:
        self._nodos_resaltados = set(nodos_ids)
        self.redibujar()

    def _calcular_posiciones(self) -> None:
        """Usa coordenadas (x, y) del dataset si existen; de lo contrario genera una grilla limpia."""
        self._posiciones_norm.clear()
        if self._grafo is None:
            return

        nodos_ids = self._grafo.obtener_todos_los_nodos()
        con_coord = []
        for nid in nodos_ids:
            nodo: NodoRed = self._grafo.obtener_nodo(nid)
            if nodo.x is not None and nodo.y is not None:
                con_coord.append((nid, nodo.x, nodo.y))

        if len(con_coord) == len(nodos_ids) and con_coord:
            xs = [x for _, x, _ in con_coord]
            ys = [y for _, _, y in con_coord]
            min_x, max_x = min(xs), max(xs)
            min_y, max_y = min(ys), max(ys)
            rango_x = (max_x - min_x) or 1.0
            rango_y = (max_y - min_y) or 1.0
            for nid, x, y in con_coord:
                # Invertimos Y para que valores mayores queden arriba como en un plano cartesiano
                self._posiciones_norm[nid] = ((x - min_x) / rango_x, 1.0 - (y - min_y) / rango_y)
        else:
            # Disposición automática en grilla cuando el dataset no trae coordenadas
            cols = max(1, math.ceil(math.sqrt(len(nodos_ids))))
            filas = max(1, math.ceil(len(nodos_ids) / cols))
            for idx, nid in enumerate(sorted(nodos_ids)):
                col = idx % cols
                fila = idx // cols
                nx = col / max(1, cols - 1)
                ny = fila / max(1, filas - 1)
                self._posiciones_norm[nid] = (nx, ny)

    def _a_pixel(self, nid: str, ancho: int, alto: int) -> tuple[float, float]:
        margen = 42
        nx, ny = self._posiciones_norm.get(nid, (0.5, 0.5))
        px = margen + nx * max(1, ancho - 2 * margen)
        py = margen + ny * max(1, alto - 2 * margen)
        return px, py

    def redibujar(self) -> None:
        self.canvas.delete("all")
        if self._grafo is None:
            return

        ancho = self.canvas.winfo_width()
        alto = self.canvas.winfo_height()
        if ancho < 50 or alto < 50:
            return

        # 1. Dibujar tuberías (aristas dirigidas)
        for tuberia in self._grafo.obtener_todas_las_aristas():
            assert isinstance(tuberia, Tuberia)
            x1, y1 = self._a_pixel(tuberia.origen, ancho, alto)
            x2, y2 = self._a_pixel(tuberia.destino, ancho, alto)

            dx, dy = x2 - x1, y2 - y1
            dist = math.hypot(dx, dy) or 1.0
            ux, uy = dx / dist, dy / dist

            # Acortamos extremos para que la flecha termine justo en el borde del círculo del nodo
            sx1, sy1 = x1 + ux * self.RADIO_NODO, y1 + uy * self.RADIO_NODO
            sx2, sy2 = x2 - ux * (self.RADIO_NODO + 2), y2 - uy * (self.RADIO_NODO + 2)

            util = 0.0
            sobrecarga = False
            if self._estado_actual is not None and tuberia.id in self._estado_actual.estados_tuberias:
                estado_t = self._estado_actual.estados_tuberias[tuberia.id]
                util = estado_t.utilizacion_pct
                sobrecarga = estado_t.en_sobrecarga
            color, _ = obtener_color_y_estado(util, sobrecarga)

            es_seleccionada = tuberia.id == self._tuberia_seleccionada
            grosor = 5 if es_seleccionada else (4 if sobrecarga else 2.5)
            tag_arista = f"pipe:{tuberia.id}"

            if es_seleccionada:
                self.canvas.create_line(sx1, sy1, sx2, sy2, fill="#1ABC9C", width=8, capstyle=tk.ROUND)

            linea_id = self.canvas.create_line(
                sx1, sy1, sx2, sy2,
                fill=color,
                width=grosor,
                arrow=tk.LAST,
                arrowshape=(9, 11, 4),
                tags=(tag_arista, "pipe"),
            )
            self.canvas.tag_bind(
                linea_id,
                "<Button-1>",
                lambda _e, pid=tuberia.id: self._clic_tuberia(pid),
            )

            # Etiqueta compacta en el punto medio
            mx, my = (sx1 + sx2) / 2, (sy1 + sy2) / 2
            lbl_id = self.canvas.create_text(
                mx, my - 7,
                text=tuberia.id,
                font=("Segoe UI", 7, "bold" if es_seleccionada else "normal"),
                fill="#2C3E50",
                tags=(tag_arista, "pipe_label"),
            )
            self.canvas.tag_bind(
                lbl_id,
                "<Button-1>",
                lambda _e, pid=tuberia.id: self._clic_tuberia(pid),
            )

        # 2. Dibujar nodos (alcantarillas, pozos, PTAR)
        for nid in self._grafo.obtener_todos_los_nodos():
            nodo: NodoRed = self._grafo.obtener_nodo(nid)
            px, py = self._a_pixel(nid, ancho, alto)
            r = self.RADIO_NODO

            if nodo.tipo == TipoNodo.SOURCE:
                fill, fg = "#2980B9", "#FFFFFF"
            elif nodo.tipo == TipoNodo.SINK:
                fill, fg = "#8E44AD", "#FFFFFF"
            else:
                fill, fg = "#ECF0F1", "#2C3E50"

            resaltado = nid in self._nodos_resaltados
            borde = "#00BCD4" if resaltado else "#2C3E50"
            ancho_borde = 3.5 if resaltado else 1.5

            self.canvas.create_oval(
                px - r, py - r, px + r, py + r,
                fill=fill,
                outline=borde,
                width=ancho_borde,
            )
            etiqueta = f"{nid}" if nodo.tipo != TipoNodo.SINK else f"{nid}*"
            self.canvas.create_text(px, py, text=etiqueta, fill=fg, font=("Segoe UI", 8, "bold"))

    def _clic_tuberia(self, tuberia_id: str) -> None:
        self._tuberia_seleccionada = tuberia_id
        self.redibujar()
        if self._on_seleccionar_tuberia is not None:
            self._on_seleccionar_tuberia(tuberia_id)
