"""Pruebas unitarias para estructuras de datos propias (Días 2–3)."""

import unittest

from config import obtener_color_y_estado
from estructuras.cola import Cola
from estructuras.grafo import GrafoDirigido
from estructuras.lista_enlazada import ListaEnlazada
from estructuras.pila import Pila
from estructuras.tabla_hash import TablaHash
from modelos.nodo_red import NodoRed, TipoNodo
from modelos.tuberia import Tuberia
from servicios.recorridos import bfs, dfs, reconstruir_camino


class TestConfiguracionBase(unittest.TestCase):
    """Verifica la escala oficial de colores de la guía."""

    def test_escala_colores_oficial(self) -> None:
        self.assertEqual(obtener_color_y_estado(0.0)[1], "Baja utilización")
        self.assertEqual(obtener_color_y_estado(25.0)[1], "Baja utilización")
        self.assertEqual(obtener_color_y_estado(40.0)[1], "Utilización moderada")
        self.assertEqual(obtener_color_y_estado(75.0)[1], "Utilización alta")
        self.assertEqual(obtener_color_y_estado(100.0)[1], "Cercana a la capacidad máxima")
        self.assertEqual(obtener_color_y_estado(105.0)[1], "Capacidad excedida")


class TestListaEnlazada(unittest.TestCase):
    """Pruebas unitarias para ListaEnlazada propia."""

    def test_agregar_obtener_e_iterar(self) -> None:
        lista: ListaEnlazada[str] = ListaEnlazada()
        self.assertTrue(lista.esta_vacia())

        lista.agregar_al_final("P1")
        lista.agregar_al_final("P2")
        lista.agregar_al_inicio("P0")

        self.assertEqual(len(lista), 3)
        self.assertEqual(lista.obtener(0), "P0")
        self.assertEqual(lista.obtener(1), "P1")
        self.assertEqual(lista.obtener_ultimo(), "P2")
        self.assertEqual(lista.a_lista(), ["P0", "P1", "P2"])

    def test_buscar_y_eliminar(self) -> None:
        lista: ListaEnlazada[int] = ListaEnlazada()
        for n in [10, 20, 30]:
            lista.agregar_al_final(n)

        self.assertEqual(lista.buscar(lambda x: x == 20), 20)
        self.assertTrue(lista.eliminar_primero_que(lambda x: x == 20))
        self.assertEqual(lista.a_lista(), [10, 30])
        self.assertTrue(lista.eliminar_primero_que(lambda x: x == 30))
        self.assertEqual(lista.obtener_ultimo(), 10)
        self.assertFalse(lista.eliminar_primero_que(lambda x: x == 99))

    def test_indice_fuera_de_rango(self) -> None:
        lista: ListaEnlazada[int] = ListaEnlazada()
        with self.assertRaises(IndexError):
            lista.obtener(0)


class TestTablaHash(unittest.TestCase):
    """Pruebas unitarias para TablaHash propia (incluyendo colisiones y rehashing)."""

    def test_insertar_actualizar_y_eliminar(self) -> None:
        tabla: TablaHash[str, int] = TablaHash(capacidad_inicial=5)
        tabla.insertar("P1", 10)
        tabla.insertar("P2", 20)
        tabla.insertar("P1", 99)  # Actualización de clave existente

        self.assertEqual(len(tabla), 2)
        self.assertEqual(tabla.obtener("P1"), 99)
        self.assertTrue("P2" in tabla)
        self.assertTrue(tabla.eliminar("P2"))
        self.assertIsNone(tabla.obtener("P2"))
        self.assertFalse(tabla.eliminar("P2"))

    def test_colisiones_y_redimensionamiento(self) -> None:
        tabla: TablaHash[str, int] = TablaHash(capacidad_inicial=4)
        for i in range(50):
            tabla.insertar(f"P{i}", i * 10)

        self.assertEqual(len(tabla), 50)
        for i in range(50):
            self.assertEqual(tabla.obtener(f"P{i}"), i * 10)


class TestGrafoDirigido(unittest.TestCase):
    """Pruebas unitarias para GrafoDirigido usando nodos/tuberías del Anexo 2."""

    def _crear_tuberia(self, tid: str, origen: str, destino: str, qmax: float) -> Tuberia:
        return Tuberia(
            id=tid,
            origen=origen,
            destino=destino,
            longitud_m=100.0,
            diametro_m=0.4,
            pendiente=0.01,
            rugosidad_manning=0.013,
            capacidad_max_m3s=qmax,
        )

    def test_construccion_y_consultas_subred(self) -> None:
        grafo = GrafoDirigido()
        grafo.agregar_nodo("6", NodoRed(id="6", tipo=TipoNodo.SOURCE))
        grafo.agregar_nodo("Q", NodoRed(id="Q", tipo=TipoNodo.MANHOLE))
        grafo.agregar_nodo("R", NodoRed(id="R", tipo=TipoNodo.MANHOLE))
        grafo.agregar_nodo("O", NodoRed(id="O", tipo=TipoNodo.MANHOLE))

        p4 = self._crear_tuberia("P4", "6", "Q", 0.03)
        p5 = self._crear_tuberia("P5", "6", "R", 0.03)
        p6 = self._crear_tuberia("P6", "Q", "O", 0.03)

        grafo.agregar_arista("P4", "6", "Q", p4)
        grafo.agregar_arista("P5", "6", "R", p5)
        grafo.agregar_arista("P6", "Q", "O", p6)

        self.assertEqual(grafo.cantidad_nodos(), 4)
        self.assertEqual(grafo.cantidad_aristas(), 3)
        self.assertEqual(grafo.obtener_vecinos("6"), ["Q", "R"])
        self.assertEqual(grafo.obtener_arista("P4"), p4)
        self.assertEqual(len(grafo.obtener_aristas_entrantes("Q")), 1)
        self.assertEqual(len(grafo.obtener_aristas_salientes("6")), 2)

    def test_validacion_ids_duplicados_y_nodos_inexistentes(self) -> None:
        grafo = GrafoDirigido()
        grafo.agregar_nodo("31", NodoRed(id="31", tipo=TipoNodo.SINK))

        with self.assertRaises(ValueError):
            grafo.agregar_nodo("31", NodoRed(id="31", tipo=TipoNodo.SINK))

        with self.assertRaises(KeyError):
            grafo.agregar_arista("P30", "29", "31", self._crear_tuberia("P30", "29", "31", 0.34))


class TestPilaYCola(unittest.TestCase):
    """Pruebas unitarias para Pila (LIFO) y Cola (FIFO) propias."""

    def test_pila_lifo_y_errores(self) -> None:
        pila: Pila[str] = Pila()
        self.assertTrue(pila.esta_vacia())
        with self.assertRaises(IndexError):
            pila.desapilar()

        pila.apilar("A")
        pila.apilar("B")
        pila.apilar("C")
        self.assertEqual(len(pila), 3)
        self.assertEqual(pila.cima(), "C")
        self.assertEqual(pila.desapilar(), "C")
        self.assertEqual(pila.desapilar(), "B")
        self.assertEqual(pila.desapilar(), "A")
        self.assertTrue(pila.esta_vacia())

    def test_cola_fifo_y_errores(self) -> None:
        cola: Cola[str] = Cola()
        self.assertTrue(cola.esta_vacia())
        with self.assertRaises(IndexError):
            cola.desencolar()

        cola.encolar("6")
        cola.encolar("Q")
        cola.encolar("R")
        self.assertEqual(len(cola), 3)
        self.assertEqual(cola.frente(), "6")
        self.assertEqual(cola.desencolar(), "6")
        self.assertEqual(cola.desencolar(), "Q")
        self.assertEqual(cola.desencolar(), "R")
        self.assertTrue(cola.esta_vacia())

    def test_cola_como_lista_no_modifica_la_cola(self) -> None:
        cola: Cola[int] = Cola()
        cola.encolar(10)
        cola.encolar(20)
        self.assertEqual(cola.como_lista(), [10, 20])
        self.assertEqual(list(cola), [10, 20])
        self.assertEqual(len(cola), 2)
        self.assertEqual(cola.desencolar(), 10)


class TestRecorridos(unittest.TestCase):
    """Pruebas de BFS, DFS y reconstrucción de caminos sobre una subred dirigida."""

    def setUp(self) -> None:
        # Subred inspirada en el Anexo 2:
        # 6 -> Q -> O -> 5
        # 6 -> R -> P -> 7
        # 5 -> N -> 7 -> 8
        self.grafo = GrafoDirigido()
        for nid in ["6", "Q", "R", "O", "P", "5", "N", "7", "8"]:
            self.grafo.agregar_nodo(nid, NodoRed(id=nid))

        aristas = [
            ("P4", "6", "Q"),
            ("P5", "6", "R"),
            ("P6", "Q", "O"),
            ("P7", "R", "P"),
            ("P8", "O", "5"),
            ("P9", "P", "7"),
            ("P11", "5", "N"),
            ("P10", "N", "7"),
            ("P14", "7", "8"),
        ]
        for pid, u, v in aristas:
            self.grafo.agregar_arista(pid, u, v, pid)

    def test_bfs_orden_por_niveles(self) -> None:
        orden = bfs(self.grafo, "6")
        # Nivel 0: 6 | Nivel 1: Q, R | Nivel 2: O, P | Nivel 3: 5, 7 | Nivel 4: N, 8
        self.assertEqual(orden, ["6", "Q", "R", "O", "P", "5", "7", "N", "8"])

    def test_dfs_orden_en_profundidad(self) -> None:
        orden = dfs(self.grafo, "6")
        # Rama izquierda completa primero: 6 -> Q -> O -> 5 -> N -> 7 -> 8, luego R -> P
        self.assertEqual(orden, ["6", "Q", "O", "5", "N", "7", "8", "R", "P"])

    def test_reconstruir_camino_existente_e_inexistente(self) -> None:
        # Camino más corto en saltos de 6 a 8 es por R -> P -> 7 -> 8 (4 saltos)
        self.assertEqual(reconstruir_camino(self.grafo, "6", "8"), ["6", "R", "P", "7", "8"])
        # No existe camino dirigido inverso de 8 hacia 6
        self.assertEqual(reconstruir_camino(self.grafo, "8", "6"), [])
        # Origen igual a destino
        self.assertEqual(reconstruir_camino(self.grafo, "7", "7"), ["7"])


if __name__ == "__main__":
    unittest.main()
