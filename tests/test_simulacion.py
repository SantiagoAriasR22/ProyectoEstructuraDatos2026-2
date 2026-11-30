"""Pruebas unitarias de simulación, fórmulas hidráulicas y validación (Días 5–6 y 10)."""

import unittest

from estructuras.grafo import GrafoDirigido
from modelos.escenario import EscenarioLluvia
from modelos.nodo_red import NodoRed, TipoNodo
from modelos.tuberia import Tuberia
from servicios.simulador import (
    SimuladorRed,
    calcular_caudal_racional,
    calcular_pasos_transito,
    calcular_porcentaje_utilizacion,
)


def _tuberia(tid: str, u: str, v: str, longitud: float, qmax: float) -> Tuberia:
    return Tuberia(
        id=tid,
        origen=u,
        destino=v,
        longitud_m=longitud,
        diametro_m=0.5,
        pendiente=0.01,
        rugosidad_manning=0.013,
        capacidad_max_m3s=qmax,
    )


class TestFormulasHidraulicas(unittest.TestCase):
    """Verifica método racional, porcentaje de utilización y tiempo de tránsito."""

    def test_metodo_racional(self) -> None:
        q = calcular_caudal_racional(coef_c=0.5, intensidad_mm_h=100.0, area_ha=2.0)
        self.assertAlmostEqual(q, 0.278, places=6)

    def test_porcentaje_utilizacion_ejemplo_guia(self) -> None:
        pct = calcular_porcentaje_utilizacion(0.06, 0.08)
        self.assertAlmostEqual(pct, 75.0, places=6)

    def test_pasos_transito_no_instantaneo(self) -> None:
        # 120 m a 1 m/s = 120 s = 2 pasos de 1 min
        self.assertEqual(calcular_pasos_transito(120.0, 1.0, 1), 2)
        # Incluso una tubería muy corta tarda al menos 1 paso (nunca 0)
        self.assertEqual(calcular_pasos_transito(10.0, 2.0, 1), 1)


class TestSimuladorRed(unittest.TestCase):
    """Pruebas de validación obligatorias: tránsito, convergencia, sobrecarga, balance y repetibilidad."""

    def test_tiempo_transito_y_descarga_en_sumidero(self) -> None:
        # Red lineal: S1 --(P1, 120m -> 2 pasos)--> M1 --(P2, 60m -> 1 paso)--> T1 (PTAR)
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=0.5))
        grafo.agregar_nodo("M1", NodoRed(id="M1", tipo=TipoNodo.MANHOLE))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "M1", _tuberia("P1", "S1", "M1", 120.0, 1.0))
        grafo.agregar_arista("P2", "M1", "T1", _tuberia("P2", "M1", "T1", 60.0, 1.0))

        # Pulso de lluvia solo en minuto 0 (I = 100 mm/h), luego 0 mm/h
        escenario = EscenarioLluvia(
            id="E_PULSO",
            nombre="Pulso",
            intensidades_mm_h=[100.0, 0.0, 0.0, 0.0, 0.0],
            duracion_min=5,
            intervalo_min=1,
        )
        sim = SimuladorRed(grafo, velocidad_referencia_ms=1.0)
        historial = sim.ejecutar(escenario)

        self.assertEqual(len(historial), 5)
        # En t=0 entra a P1, pero NO llega todavía a P2 ni a T1
        self.assertGreater(sim.obtener_estado(0).estados_tuberias["P1"].caudal_m3s, 0.0)
        self.assertAlmostEqual(sim.obtener_estado(0).estados_tuberias["P2"].caudal_m3s, 0.0)
        self.assertAlmostEqual(sim.obtener_estado(0).caudal_descarga_ptar_m3s, 0.0)

        # P1 tarda 2 pasos -> llega a M1 (entra a P2) en paso 2
        self.assertGreater(sim.obtener_estado(2).estados_tuberias["P2"].caudal_m3s, 0.0)
        # P2 tarda 1 paso -> llega a T1 (PTAR) en paso 3
        self.assertGreater(sim.obtener_estado(3).caudal_descarga_ptar_m3s, 0.0)

        ok_masa, error = sim.verificar_conservacion_masa()
        self.assertTrue(ok_masa, f"Se perdió masa: error={error}")

    def test_convergencia_y_sobrecarga_sin_perdida_de_masa(self) -> None:
        # Dos fuentes S1 y S2 convergen en M1, que sale por P3 con capacidad pequeña (forzando sobrecarga)
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=0.5))
        grafo.agregar_nodo("S2", NodoRed(id="S2", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=0.5))
        grafo.agregar_nodo("M1", NodoRed(id="M1", tipo=TipoNodo.MANHOLE))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))

        grafo.agregar_arista("P1", "S1", "M1", _tuberia("P1", "S1", "M1", 60.0, 0.5))
        grafo.agregar_arista("P2", "S2", "M1", _tuberia("P2", "S2", "M1", 60.0, 0.5))
        # Q de cada fuente con I=100 es 0.139 m³/s -> convergencia = 0.278 m³/s > Qmax(P3)=0.10 m³/s
        grafo.agregar_arista("P3", "M1", "T1", _tuberia("P3", "M1", "T1", 60.0, 0.10))

        escenario = EscenarioLluvia(
            id="E_SOBRE",
            nombre="Sobrecarga",
            intensidades_mm_h=[100.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            duracion_min=6,
            intervalo_min=1,
        )
        sim = SimuladorRed(grafo, velocidad_referencia_ms=1.0)
        sim.ejecutar(escenario)

        # En paso 1 llegan ambos caudales a M1 y P3 entra en sobrecarga (>100%)
        estado_p3_t1 = sim.obtener_estado(1).estados_tuberias["P3"]
        self.assertTrue(estado_p3_t1.en_sobrecarga)
        self.assertGreater(estado_p3_t1.utilizacion_pct, 200.0)
        self.assertGreater(estado_p3_t1.exceso_m3s, 0.0)
        self.assertGreater(sim.obtener_estado(1).volumen_almacenado_nodos_m3["M1"], 0.0)

        # Cuando deja de llover, el agua almacenada se drena y todo llega al sumidero T1
        estado_final = sim.obtener_estado(5)
        self.assertAlmostEqual(
            estado_final.volumen_descargado_acumulado_m3,
            estado_final.volumen_ingresado_acumulado_m3,
            places=5,
        )

        ok_masa, error = sim.verificar_conservacion_masa()
        self.assertTrue(ok_masa, f"Error de conservación de masa: {error}")

    def test_bifurcacion_y_consistencia_repetibilidad(self) -> None:
        # S1 bifurca hacia P1 (Qmax=0.3) y P2 (Qmax=0.1) -> 75% y 25% proporcional
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=0.5))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_nodo("T2", NodoRed(id="T2", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "T1", _tuberia("P1", "S1", "T1", 60.0, 0.3))
        grafo.agregar_arista("P2", "S1", "T2", _tuberia("P2", "S1", "T2", 60.0, 0.1))

        escenario = EscenarioLluvia(
            id="E_BIF",
            nombre="Bifurcación",
            intensidades_mm_h=[80.0, 80.0, 0.0],
            duracion_min=3,
            intervalo_min=1,
        )
        sim = SimuladorRed(grafo, velocidad_referencia_ms=1.0, regla_distribucion="proporcional_capacidad")
        h1 = sim.ejecutar(escenario).a_lista()
        h2 = sim.ejecutar(escenario).a_lista()

        # Consistencia exacta al repetir el mismo escenario
        self.assertEqual(len(h1), len(h2))
        for e1, e2 in zip(h1, h2):
            self.assertEqual(e1.estados_tuberias, e2.estados_tuberias)
            self.assertAlmostEqual(e1.caudal_descarga_ptar_m3s, e2.caudal_descarga_ptar_m3s)

        # Proporción 3:1 entre P1 y P2
        q_p1 = h1[0].estados_tuberias["P1"].caudal_m3s
        q_p2 = h1[0].estados_tuberias["P2"].caudal_m3s
        self.assertAlmostEqual(q_p1 / q_p2, 3.0, places=6)


if __name__ == "__main__":
    unittest.main()
