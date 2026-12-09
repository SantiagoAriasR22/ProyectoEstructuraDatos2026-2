"""Lienzo interactivo para visualizar el grafo dirigido y su escala de colores.

Incluye animación de llenado progresivo y flujo continuo (RF03 y RF07):
- Capa base gris: topología fija de la red con flecha sutil al destino.
- Capa de agua: se llena desde el origen hasta el frente real de la tubería.
- Capa de corriente: línea punteada animada sobre el tramo con agua.

Los ítems del Canvas se crean una sola vez (al cargar el grafo o al redimensionar)
y se actualizan con ``coords``/``itemconfigure`` en cada fotograma, evitando
parpadeos y manteniendo la animación fluida.
"""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk
from typing import Callable

from config import (
    COLOR_CAPACIDAD_EXCEDIDA,
    ESCALA_COLORES,
    obtener_color_y_estado,
)
from estructuras.grafo import GrafoDirigido
from modelos.estado_simulacion import EstadoInstante, EstadoTuberia
from modelos.nodo_red import NodoRed, TipoNodo
from modelos.tuberia import Tuberia


class LienzoGrafo(ttk.Frame):
    """Dibuja nodos y tuberías dirigidas con colores y animación de flujo."""

    RADIO_NODO = 14
    COLOR_TUBO_BASE = "#CFD8DC"
    COLOR_FLUJO = "#E3F2FD"
    COLOR_RESALTADO = "#1ABC9C"
    ANCHO_FLUJO = 1.5
    PATRON_FLUJO = (6, 8)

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

        # Ítems persistentes del Canvas (no se recrean en cada fotograma)
        self._items_tuberia: dict[str, dict[str, int]] = {}
        self._items_nodo: dict[str, dict[str, int]] = {}
        self._geometria: dict[str, tuple[float, float, float, float]] = {}
        self._fase_flujo: int = 0
        self._dashoffset_soportado: bool | None = None

        self.canvas = tk.Canvas(self, bg="#FAFAFA", highlightthickness=1, highlightbackground="#CCCCCC")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda _e: self.redibujar())

        self._construir_leyenda()

    # ------------------------------------------------------------------ leyenda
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

    # ------------------------------------------------------------------ API
    def cargar_grafo(self, grafo: GrafoDirigido) -> None:
        """Asigna un nuevo grafo y calcula coordenadas normalizadas en [0, 1]."""
        self._grafo = grafo
        self._estado_actual = None
        self._tuberia_seleccionada = None
        self._nodos_resaltados.clear()
        self._calcular_posiciones()
        self.redibujar()

    def actualizar_estado(
        self,
        estado: EstadoInstante | None,
        estado_siguiente: EstadoInstante | None = None,
        alpha: float = 0.0,
        fase_flujo: int = 0,
    ) -> None:
        """Actualiza colores y avance del agua, interpolando entre dos instantes.

        ``alpha`` interpola el frente entre ``estado`` (0.0) y ``estado_siguiente``
        (1.0). Los ítems se actualizan en sitio para no parpadear.
        """
        self._estado_actual = estado
        self._fase_flujo = int(fase_flujo)
        if self._grafo is None or not self._items_tuberia:
            return

        alpha = min(1.0, max(0.0, float(alpha)))
        for tuberia in self._grafo.obtener_todas_las_aristas():
            assert isinstance(tuberia, Tuberia)

            est0 = estado.estados_tuberias.get(tuberia.id) if estado is not None else None
            est1 = (
                estado_siguiente.estados_tuberias.get(tuberia.id)
                if estado_siguiente is not None
                else None
            )
            c0 = self._progreso_cola_de(estado, tuberia.id)
            f0 = self._progreso_de(estado, tuberia.id)

            if estado_siguiente is None:
                p_cola, p_frente = c0, f0
            else:
                c1 = self._progreso_cola_de(estado_siguiente, tuberia.id)
                f1 = self._progreso_de(estado_siguiente, tuberia.id)
                tiene_agua_0 = f0 > c0
                tiene_agua_1 = f1 > c1
                if tiene_agua_0 and tiene_agua_1:
                    p_cola = c0 + alpha * (c1 - c0)
                    p_frente = f0 + alpha * (f1 - f0)
                elif tiene_agua_0 and not tiene_agua_1:
                    # El bloque termina de salir: se desliza hasta el destino
                    # en lugar de retroceder hacia el origen.
                    p_cola = c0 + alpha * (1.0 - c0)
                    p_frente = f0 + alpha * (1.0 - f0)
                elif (not tiene_agua_0) and tiene_agua_1:
                    # El bloque recién empieza a entrar.
                    p_cola = alpha * c1
                    p_frente = alpha * f1
                else:
                    p_cola = 0.0
                    p_frente = 0.0

            p_cola = min(1.0, max(0.0, p_cola))
            p_frente = min(1.0, max(0.0, p_frente))
            if p_frente < p_cola:
                p_frente = p_cola

            estado_visual = est0 if est0 is not None else est1
            if est0 is None or (
                f0 <= c0 and est1 is not None and f1 > c1
            ):
                # Al empezar a entrar, toma el color del estado que ya trae agua.
                estado_visual = est1
            self._actualizar_tuberia(tuberia.id, p_cola, p_frente, estado_visual)

        self._actualizar_nodos()

    def seleccionar_tuberia(self, tuberia_id: str | None) -> None:
        self._tuberia_seleccionada = tuberia_id
        if self._estado_actual is not None:
            self.actualizar_estado(self._estado_actual, None, 0.0, self._fase_flujo)
        else:
            for tid in self._items_tuberia:
                self._actualizar_tuberia(tid, 0.0, 0.0, None)

    def resaltar_nodos(self, nodos_ids: list[str]) -> None:
        self._nodos_resaltados = set(nodos_ids)
        self._actualizar_nodos()

    # ---------------------------------------------------------------- dibujo
    def _calcular_posiciones(self) -> None:
        """Usa coordenadas (x, y) del dataset si existen; si no, genera una grilla."""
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
                # Invertimos Y para que valores mayores queden arriba
                self._posiciones_norm[nid] = ((x - min_x) / rango_x, 1.0 - (y - min_y) / rango_y)
        else:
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
        """Reconstruye los ítems del Canvas (solo al cargar o redimensionar)."""
        self.canvas.delete("all")
        self._items_tuberia.clear()
        self._items_nodo.clear()
        self._geometria.clear()

        if self._grafo is None:
            return

        ancho = self.canvas.winfo_width()
        alto = self.canvas.winfo_height()
        if ancho < 50 or alto < 50:
            return

        self._dibujar_tuberias(ancho, alto)
        self._dibujar_nodos(ancho, alto)

        if self._estado_actual is not None:
            self.actualizar_estado(self._estado_actual, None, 0.0, self._fase_flujo)
        else:
            for tid in self._items_tuberia:
                self._actualizar_tuberia(tid, 0.0, 0.0, None)
            self._actualizar_nodos()

    def _dibujar_tuberias(self, ancho: int, alto: int) -> None:
        assert self._grafo is not None
        for tuberia in self._grafo.obtener_todas_las_aristas():
            assert isinstance(tuberia, Tuberia)
            x1, y1 = self._a_pixel(tuberia.origen, ancho, alto)
            x2, y2 = self._a_pixel(tuberia.destino, ancho, alto)

            dx, dy = x2 - x1, y2 - y1
            dist = math.hypot(dx, dy) or 1.0
            ux, uy = dx / dist, dy / dist

            # Recorte para que la flecha termine en el borde del círculo del nodo
            sx1 = x1 + ux * self.RADIO_NODO
            sy1 = y1 + uy * self.RADIO_NODO
            sx2 = x2 - ux * (self.RADIO_NODO + 2)
            sy2 = y2 - uy * (self.RADIO_NODO + 2)
            self._geometria[tuberia.id] = (sx1, sy1, sx2, sy2)

            tag = f"pipe:{tuberia.id}"
            # 0) Resaltado de selección (debajo de todo)
            resaltado = self.canvas.create_line(
                sx1, sy1, sx2, sy2,
                fill=self.COLOR_RESALTADO,
                width=8,
                capstyle=tk.ROUND,
                state=tk.HIDDEN,
            )
            # 1) Tubo base gris con flecha sutil en el destino
            base = self.canvas.create_line(
                sx1, sy1, sx2, sy2,
                fill=self.COLOR_TUBO_BASE,
                width=2,
                arrow=tk.LAST,
                arrowshape=(8, 10, 4),
                tags=(tag, "pipe"),
            )
            # 2) Barra de llenado progresivo (agua)
            agua = self.canvas.create_line(
                sx1, sy1, sx1, sy1,
                fill="#2ECC71",
                width=4,
                arrow=tk.LAST,
                arrowshape=(7, 9, 3),
                state=tk.HIDDEN,
                tags=(tag, "pipe"),
            )
            # 3) Corriente animada (línea punteada fina)
            flujo = self.canvas.create_line(
                sx1, sy1, sx1, sy1,
                fill=self.COLOR_FLUJO,
                width=self.ANCHO_FLUJO,
                dash=self.PATRON_FLUJO,
                state=tk.HIDDEN,
                tags=(tag, "pipe"),
            )

            mx, my = (sx1 + sx2) / 2, (sy1 + sy2) / 2
            etiqueta = self.canvas.create_text(
                mx, my - 7,
                text=tuberia.id,
                font=("Segoe UI", 7),
                fill="#2C3E50",
                tags=(tag, "pipe_label"),
            )

            for item in (base, agua, flujo, etiqueta):
                self.canvas.tag_bind(item, "<Button-1>", lambda _e, pid=tuberia.id: self._clic_tuberia(pid))

            self._items_tuberia[tuberia.id] = {
                "highlight": resaltado,
                "base": base,
                "agua": agua,
                "flujo": flujo,
                "label": etiqueta,
            }

    def _dibujar_nodos(self, ancho: int, alto: int) -> None:
        assert self._grafo is not None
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

            circulo = self.canvas.create_oval(
                px - r, py - r, px + r, py + r,
                fill=fill,
                outline=borde,
                width=ancho_borde,
            )
            etiqueta = f"{nid}" if nodo.tipo != TipoNodo.SINK else f"{nid}*"
            texto = self.canvas.create_text(px, py, text=etiqueta, fill=fg, font=("Segoe UI", 8, "bold"))

            self._items_nodo[nid] = {"circulo": circulo, "texto": texto}

    def _actualizar_nodos(self) -> None:
        for nid, items in self._items_nodo.items():
            resaltado = nid in self._nodos_resaltados
            self.canvas.itemconfigure(
                items["circulo"],
                outline="#00BCD4" if resaltado else "#2C3E50",
                width=3.5 if resaltado else 1.5,
            )

    # --------------------------------------------------------------- estado
    @staticmethod
    def _progreso_de(estado: EstadoInstante | None, tuberia_id: str) -> float:
        if estado is None:
            return 0.0
        est = estado.estados_tuberias.get(tuberia_id)
        if est is None:
            return 0.0
        return min(1.0, max(0.0, est.progreso_frente))

    @staticmethod
    def _progreso_cola_de(estado: EstadoInstante | None, tuberia_id: str) -> float:
        if estado is None:
            return 0.0
        est = estado.estados_tuberias.get(tuberia_id)
        if est is None:
            return 0.0
        return min(1.0, max(0.0, est.progreso_cola))

    def _actualizar_tuberia(
        self,
        tuberia_id: str,
        p_cola: float,
        p_frente: float,
        estado_t: EstadoTuberia | None,
    ) -> None:
        items = self._items_tuberia.get(tuberia_id)
        geometria = self._geometria.get(tuberia_id)
        if items is None or geometria is None:
            return

        x1, y1, x2, y2 = geometria
        seleccionada = tuberia_id == self._tuberia_seleccionada

        self.canvas.coords(items["highlight"], x1, y1, x2, y2)
        self.canvas.itemconfigure(
            items["highlight"],
            state=tk.NORMAL if seleccionada else tk.HIDDEN,
        )
        self.canvas.itemconfigure(items["base"], width=3 if seleccionada else 2)
        self.canvas.itemconfigure(
            items["label"],
            font=("Segoe UI", 7, "bold" if seleccionada else "normal"),
        )

        if estado_t is None or (p_frente - p_cola) <= 1e-4:
            self.canvas.itemconfigure(items["agua"], state=tk.HIDDEN)
            self.canvas.itemconfigure(items["flujo"], state=tk.HIDDEN)
            return

        x_cola = x1 + p_cola * (x2 - x1)
        y_cola = y1 + p_cola * (y2 - y1)
        x_frente = x1 + p_frente * (x2 - x1)
        y_frente = y1 + p_frente * (y2 - y1)

        # El color refleja el agua que sigue viajando: un bloque que entró al
        # 100 % se mantiene rojo aunque la entrada actual sea 0.
        util_visual = max(estado_t.utilizacion_pct, estado_t.utilizacion_transito_pct)
        color, _ = obtener_color_y_estado(util_visual, estado_t.en_sobrecarga)

        self.canvas.coords(items["agua"], x_cola, y_cola, x_frente, y_frente)
        self.canvas.itemconfigure(
            items["agua"],
            state=tk.NORMAL,
            fill=color,
            width=5 if seleccionada else 4,
            arrow=tk.LAST,
        )

        self.canvas.coords(items["flujo"], x_cola, y_cola, x_frente, y_frente)
        self.canvas.itemconfigure(items["flujo"], state=tk.NORMAL)
        self._animar_corriente(items["flujo"])

    def _soporta_dashoffset(self) -> bool:
        if self._dashoffset_soportado is None:
            item: int | None = None
            try:
                item = self.canvas.create_line(0, 0, 1, 1, dash=(1, 1))
                self.canvas.itemconfigure(item, dashoffset=1)
                self._dashoffset_soportado = True
            except tk.TclError:
                self._dashoffset_soportado = False
            finally:
                if item is not None:
                    try:
                        self.canvas.delete(item)
                    except tk.TclError:
                        pass
        return self._dashoffset_soportado

    def _animar_corriente(self, item: int) -> None:
        if self._soporta_dashoffset():
            desplazamiento = (self._fase_flujo * 2) % 14
            try:
                self.canvas.itemconfigure(item, dashoffset=desplazamiento)
            except tk.TclError:
                pass
        else:
            # Respaldo para versiones de Tk sin -dashoffset
            patron = (6, 8) if self._fase_flujo % 2 == 0 else (4, 10)
            self.canvas.itemconfigure(item, dash=patron)

    def _clic_tuberia(self, tuberia_id: str) -> None:
        self.seleccionar_tuberia(tuberia_id)
        if self._on_seleccionar_tuberia is not None:
            self._on_seleccionar_tuberia(tuberia_id)
