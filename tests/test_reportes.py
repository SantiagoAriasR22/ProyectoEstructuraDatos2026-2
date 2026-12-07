"""Pruebas unitarias para tuberías críticas, comparación de escenarios y reportes (Día 7)."""

import tempfile
import unittest
from pathlib import Path

from config import DATA_DIR
from estructuras.grafo import GrafoDirigido
from modelos.escenario import EscenarioLluvia
from modelos.nodo_red import NodoRed, TipoNodo
from modelos.tuberia import Tuberia
from servicios.cargador_datos import cargar_red_y_escenarios
from servicios.recorridos import reconstruir_camino
from servicios.reportes import (
    analizar_escenario,
    comparar_escenarios,
    exportar_reporte_archivo,
    generar_reporte_comparativo,
    generar_reporte_escenario,
    identificar_tuberias_criticas,
)
from servicios.simulador import SimuladorRed


class TestReportesYComparacion(unittest.TestCase):
    """Verifica clasificación de tuberías críticas, comparación entre escenarios y exportación."""

    def setUp(self) -> None:
        self.grafo = GrafoDirigido()
        self.grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=0.6))
        self.grafo.agregar_nodo("M1", NodoRed(id="M1", tipo=TipoNodo.MANHOLE))
        self.grafo.agregar_nodo("PTAR", NodoRed(id="PTAR", tipo=TipoNodo.SINK))

        # P1 tiene capacidad holgada (0.50); P2 es cuello de botella (0.08)
        self.grafo.agregar_arista(
            "P1", "S1", "M1",
            Tuberia("P1", "S1", "M1", 60.0, 0.6, 0.01, 0.013, 0.50),
        )
        self.grafo.agregar_arista(
            "P2", "M1", "PTAR",
            Tuberia("P2", "M1", "PTAR", 60.0, 0.3, 0.01, 0.013, 0.08),
        )

        self.escenario_leve = EscenarioLluvia(
            id="E1", nombre="Lluvia Leve", intensidades_mm_h=[20.0, 20.0, 0.0, 0.0], duracion_min=4, intervalo_min=1
        )
        self.escenario_fuerte = EscenarioLluvia(
            id="E2", nombre="Tormenta Fuerte", intensidades_mm_h=[90.0, 90.0, 0.0, 0.0, 0.0], duracion_min=5, intervalo_min=1
        )

    def test_identificar_criticas_y_analizar_escenario(self) -> None:
        sim = SimuladorRed(self.grafo, velocidad_referencia_ms=1.0)
        historial = sim.ejecutar(self.escenario_fuerte)

        # En paso 1 el agua llega a P2 (cuello de botella) y supera el 100%
        criticas_t1 = identificar_tuberias_criticas(sim.obtener_estado(1), top_n=2)
        self.assertEqual(criticas_t1[0].tuberia_id, "P2")
        self.assertTrue(criticas_t1[0].en_sobrecarga)

        resumen = analizar_escenario(self.escenario_fuerte, historial)
        self.assertEqual(resumen.tuberia_mas_critica, "P2")
        self.assertEqual(resumen.cantidad_tuberias_sobrecargadas, 1)
        self.assertGreater(resumen.caudal_pico_ptar_m3s, 0.0)

        texto_reporte = generar_reporte_escenario(resumen)
        self.assertIn("Tormenta Fuerte", texto_reporte)
        self.assertIn("P2", texto_reporte)
        self.assertIn("PTAR Punta Canoa", texto_reporte)
        self.assertIn("Volumen rebosado", texto_reporte)
        self.assertGreaterEqual(resumen.volumen_rebosado_m3, 0.0)

    def test_desempate_criticas_por_demanda_relativa(self) -> None:
        """Dos tuberías al 100 % se ordenan por exceso/demanda, no por acumulación."""
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=2.0, coef_escorrentia=1.0))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_nodo("T2", NodoRed(id="T2", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "T1", Tuberia("P1", "S1", "T1", 60.0, 0.3, 0.01, 0.013, 0.10))
        grafo.agregar_arista("P2", "S1", "T2", Tuberia("P2", "S1", "T2", 60.0, 0.5, 0.01, 0.013, 0.20))

        escenario = EscenarioLluvia(
            id="E_TIE",
            nombre="Empate",
            intensidades_mm_h=[100.0],
            duracion_min=1,
            intervalo_min=1,
            es_constante=True,
        )
        sim = SimuladorRed(grafo)
        estado = sim.ejecutar(escenario).obtener_ultimo()
        criticas = identificar_tuberias_criticas(estado, top_n=2)

        self.assertEqual([c.tuberia_id for c in criticas], ["P2", "P1"])
        self.assertAlmostEqual(criticas[0].utilizacion_pct, 100.0, places=9)
        self.assertAlmostEqual(criticas[1].utilizacion_pct, 100.0, places=9)
        self.assertGreater(criticas[0].exceso_m3s, criticas[1].exceso_m3s)

    def test_comparacion_escenarios_y_exportacion(self) -> None:
        sim = SimuladorRed(self.grafo, velocidad_referencia_ms=1.0)
        res_leve = analizar_escenario(self.escenario_leve, sim.ejecutar(self.escenario_leve))
        res_fuerte = analizar_escenario(self.escenario_fuerte, sim.ejecutar(self.escenario_fuerte))

        ordenados = comparar_escenarios([res_leve, res_fuerte])
        self.assertEqual(ordenados[0].escenario_id, "E2")
        self.assertGreater(ordenados[0].utilizacion_max_global_pct, ordenados[1].utilizacion_max_global_pct)

        reporte_comp = generar_reporte_comparativo([res_leve, res_fuerte])
        self.assertIn("Escenario de mayor exigencia: Tormenta Fuerte", reporte_comp)
        self.assertIn("Rebose", reporte_comp)

        with tempfile.TemporaryDirectory() as tmp:
            ruta = exportar_reporte_archivo(reporte_comp, Path(tmp) / "reporte.txt")
            self.assertTrue(ruta.exists())
            self.assertIn("Lluvia Leve", ruta.read_text(encoding="utf-8"))

    def test_series_temporales_del_resumen(self) -> None:
        """Las series de las gráficas tienen la longitud y monotonía esperadas."""
        sim = SimuladorRed(self.grafo, velocidad_referencia_ms=1.0)
        historial = sim.ejecutar(self.escenario_fuerte)
        resumen = analizar_escenario(self.escenario_fuerte, historial)

        n = len(historial)
        self.assertEqual(resumen.tiempos_min, [0, 1, 2, 3, 4])
        self.assertEqual(resumen.duracion_simulada_min, 5)
        self.assertEqual(len(resumen.serie_q_ptar), n)
        self.assertEqual(len(resumen.serie_rebose_acum), n)
        self.assertEqual(len(resumen.serie_sobrecargadas), n)
        self.assertGreaterEqual(max(resumen.serie_sobrecargadas), 1)
        self.assertEqual(len(resumen.series_tuberias), 2)

        for serie in resumen.series_tuberias.values():
            for clave in ("q_trans", "q_dem", "utilizacion", "sobrecarga", "vol_acum"):
                self.assertEqual(len(serie[clave]), n)
            volumenes = serie["vol_acum"]
            self.assertTrue(all(b >= a for a, b in zip(volumenes, volumenes[1:])))
            self.assertIsInstance(serie["qmax"], float)
            self.assertIn(serie["minuto_primera_llegada"], (None, 0, 1, 2, 3, 4))

    def test_integracion_dataset_demo_bicentenario(self) -> None:
        """Verifica carga completa del dataset demo (Anexo 2), rutas a PTAR y conservación de masa."""
        ruta_demo = DATA_DIR / "demo_bicentenario"
        if not ruta_demo.exists():
            self.skipTest("El dataset demo no está presente en el entorno.")
        grafo, escenarios = cargar_red_y_escenarios(ruta_demo)

        self.assertEqual(grafo.cantidad_nodos(), 46)
        self.assertEqual(grafo.cantidad_aristas(), 59)
        self.assertEqual(len(escenarios), 3)

        # Toda fuente del Anexo 2 debe tener una ruta dirigida hacia el sumidero 31 (PTAR)
        for fuente in ("6", "9", "1", "27", "19", "20", "18", "17"):
            ruta = reconstruir_camino(grafo, fuente, "31")
            self.assertTrue(len(ruta) >= 2, f"La fuente {fuente} no llega al sumidero 31")
            self.assertEqual(ruta[-1], "31")

        # Simular los 3 escenarios y verificar conservación de masa exacta
        resumenes = []
        for esc in escenarios:
            sim = SimuladorRed(grafo)
            hist = sim.ejecutar(esc)
            ok_masa, error = sim.verificar_conservacion_masa()
            self.assertTrue(ok_masa, f"Error de masa en {esc.nombre}: {error}")
            resumenes.append(analizar_escenario(esc, hist))

        ordenados = comparar_escenarios(resumenes)
        self.assertEqual(ordenados[0].escenario_id, "E3")
        self.assertGreater(ordenados[0].cantidad_tuberias_sobrecargadas, 0)


if __name__ == "__main__":
    unittest.main()

