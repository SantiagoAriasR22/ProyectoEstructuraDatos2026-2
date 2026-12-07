"""Pruebas unitarias para la carga y validación de archivos CSV/Excel (RF01, RF02)."""

import tempfile
import unittest
from pathlib import Path

from config import ARCHIVO_DATASET_DEFECTO
from modelos.nodo_red import TipoNodo
from servicios.cargador_datos import ErrorCargaDatos, cargar_red_y_escenarios
from servicios.simulador import SimuladorRed


class TestCargadorDatosCSV(unittest.TestCase):
    """Verifica la carga correcta del grafo, atributos y manejo de errores desde CSV."""

    def _escribir_csv(self, carpeta: Path, nombre: str, contenido: str) -> None:
        (carpeta / nombre).write_text(contenido.strip() + "\n", encoding="utf-8")

    def test_carga_completa_csv_valida(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            self._escribir_csv(carpeta, "sources.csv", "id,x,y\n6,10,100\n")
            self._escribir_csv(carpeta, "sinks.csv", "id,x,y\n31,0,0\n")
            self._escribir_csv(
                carpeta,
                "pipes.csv",
                """
id,origen,destino,longitud_m,diametro_m,pendiente,manning,qmax
P4,6,Q,120.0,0.4,0.01,0.013,0.03
P30,Q,31,200.0,0.8,0.008,0.013,0.34
                """,
            )
            self._escribir_csv(
                carpeta,
                "drainage_basin.csv",
                "nodo_id,area_ha,coef_escorrentia\n6,1.5,0.65\n",
            )
            self._escribir_csv(
                carpeta,
                "precipitation_scenarios.csv",
                """
id,nombre,descripcion,duracion_min,intervalo_min,intensidad_mm_h
E1,Lluvia Moderada,Evento constante,30,1,45.0
E2,Tormenta Pico,Perfil variable,4,1,20|50|80|30
                """,
            )

            grafo, escenarios = cargar_red_y_escenarios(carpeta)

            self.assertEqual(grafo.cantidad_nodos(), 3)
            self.assertEqual(grafo.cantidad_aristas(), 2)

            nodo_fuente = grafo.obtener_nodo("6")
            nodo_pozo = grafo.obtener_nodo("Q")
            nodo_sumidero = grafo.obtener_nodo("31")
            self.assertEqual(nodo_fuente.tipo, TipoNodo.SOURCE)
            self.assertEqual(nodo_pozo.tipo, TipoNodo.MANHOLE)
            self.assertEqual(nodo_sumidero.tipo, TipoNodo.SINK)
            self.assertAlmostEqual(nodo_fuente.area_drenaje_ha, 1.5)
            self.assertAlmostEqual(nodo_fuente.coef_escorrentia, 0.65)

            tuberia_p4 = grafo.obtener_arista("P4")
            self.assertAlmostEqual(tuberia_p4.capacidad_max_m3s, 0.03)
            self.assertEqual(grafo.obtener_vecinos("6"), ["Q"])

            self.assertEqual(len(escenarios), 2)
            self.assertEqual(len(escenarios[0].intensidades_mm_h), 30)
            self.assertTrue(escenarios[0].es_constante)
            self.assertEqual(escenarios[1].intensidades_mm_h, [20.0, 50.0, 80.0, 30.0])
            self.assertFalse(escenarios[1].es_constante)

    def test_rechaza_tuberia_duplicada(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            self._escribir_csv(
                carpeta,
                "pipes.csv",
                """
id,origen,destino,longitud_m,diametro_m,pendiente,manning,qmax
P1,A,B,100,0.4,0.01,0.013,0.05
P1,B,C,100,0.4,0.01,0.013,0.05
                """,
            )
            with self.assertRaises(ErrorCargaDatos):
                cargar_red_y_escenarios(carpeta)

    def test_rechaza_qmax_invalido_y_ruta_inexistente(self) -> None:
        with self.assertRaises(ErrorCargaDatos):
            cargar_red_y_escenarios(Path("ruta_que_no_existe_12345"))

        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            self._escribir_csv(
                carpeta,
                "pipes.csv",
                """
id,origen,destino,longitud_m,diametro_m,pendiente,manning,qmax
P1,A,B,100,0.4,0.01,0.013,0
                """,
            )
            with self.assertRaises(ErrorCargaDatos):
                cargar_red_y_escenarios(carpeta)

    def test_soporta_csv_con_punto_y_coma_y_coma_decimal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            self._escribir_csv(
                carpeta,
                "pipes.csv",
                """
id;origen;destino;longitud_m;diametro_m;pendiente;manning;qmax
P4;6;Q;120,5;0,4;0,01;0,013;0,03
                """,
            )
            grafo, _ = cargar_red_y_escenarios(carpeta)
            self.assertAlmostEqual(grafo.obtener_arista("P4").longitud_m, 120.5)

    def test_carga_dataset_oficial_xlsx(self) -> None:
        """Verifica la carga real y simulación del archivo DataSetBicentenario.xlsx del docente."""
        if not ARCHIVO_DATASET_DEFECTO.exists():
            self.skipTest("DataSetBicentenario.xlsx no está presente en el entorno.")

        grafo, escenarios = cargar_red_y_escenarios(ARCHIVO_DATASET_DEFECTO)
        self.assertEqual(grafo.cantidad_nodos(), 46)
        self.assertEqual(grafo.cantidad_aristas(), 59)
        self.assertEqual(len(escenarios), 5)

        # Verifica cuenca global distribuida entre las 8 fuentes (suma = 388 ha, C = 0.75)
        fuentes = [
            grafo.obtener_nodo(nid)
            for nid in grafo.obtener_todos_los_nodos()
            if grafo.obtener_nodo(nid).tipo == TipoNodo.SOURCE
        ]
        self.assertEqual(len(fuentes), 8)
        self.assertAlmostEqual(sum(f.area_drenaje_ha for f in fuentes), 388.0, places=5)
        self.assertAlmostEqual(fuentes[0].coef_escorrentia, 0.75, places=5)

        # Verifica nombres e intensidades de los 5 escenarios oficiales
        self.assertEqual(escenarios[0].nombre, "Dry weather")
        self.assertEqual(escenarios[0].intensidades_mm_h[0], 0.0)
        self.assertEqual(escenarios[-1].nombre, "Extreme rain")
        self.assertEqual(escenarios[-1].intensidades_mm_h[0], 100.0)
        # Los escenarios del Excel son de intensidad constante y perfil minutal
        self.assertTrue(all(e.es_constante for e in escenarios))
        self.assertEqual(len(escenarios[-1].intensidades_mm_h), 60)

        # Simula escenario Moderate rain y verifica conservación de masa exacta
        sim = SimuladorRed(grafo)
        sim.ejecutar(escenarios[2], duracion_min=30, intervalo_min=1)
        ok_masa, error = sim.verificar_conservacion_masa()
        self.assertTrue(ok_masa, f"Error de masa en DataSetBicentenario.xlsx: {error}")


if __name__ == "__main__":
    unittest.main()

