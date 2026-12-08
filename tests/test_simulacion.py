"""Pruebas unitarias de simulación, fórmulas hidráulicas y validación (Días 5–6 y 10)."""

import unittest

from config import ARCHIVO_DATASET_DEFECTO
from estructuras.grafo import GrafoDirigido
from modelos.escenario import EscenarioLluvia
from modelos.nodo_red import NodoRed, TipoNodo
from modelos.tuberia import Tuberia
from servicios.cargador_datos import cargar_red_y_escenarios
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

        # En paso 1 llegan ambos caudales a M1 y P3 entra en sobrecarga. La
        # utilización se mide con el caudal TRANSPORTADO (acotado a 100 %) y la
        # sobrecarga con la DEMANDA instantánea.
        estado_p3_t1 = sim.obtener_estado(1).estados_tuberias["P3"]
        self.assertTrue(estado_p3_t1.en_sobrecarga)
        self.assertLessEqual(estado_p3_t1.utilizacion_pct, 100.0)
        self.assertAlmostEqual(estado_p3_t1.utilizacion_pct, 100.0, places=9)
        self.assertGreater(estado_p3_t1.exceso_m3s, 0.0)
        self.assertAlmostEqual(estado_p3_t1.caudal_demanda_m3s, 0.278, places=3)
        self.assertAlmostEqual(estado_p3_t1.caudal_m3s, 0.10, places=6)
        self.assertGreater(sim.obtener_estado(1).volumen_almacenado_nodos_m3["M1"], 0.0)

        # Con el modelo de 3 recipientes, parte del excedente se pierde como
        # rebose externo (no retorna); la conservación global sigue exacta.
        estado_final = sim.obtener_estado(5)
        self.assertGreater(estado_final.volumen_rebosado_m3, 0.0)
        total_sistema = (
            estado_final.volumen_descargado_acumulado_m3
            + estado_final.volumen_rebosado_m3
            + estado_final.volumen_almacenado_total_m3
            + estado_final.volumen_empozado_m3
            + estado_final.volumen_en_transito_m3
        )
        self.assertAlmostEqual(
            total_sistema,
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

    def test_utilizacion_acotada_y_demanda_estable_dataset_oficial(self) -> None:
        """P0.1: O en [0, 100] y demanda/exceso de P43 estables en lluvia constante."""
        if not ARCHIVO_DATASET_DEFECTO.exists():
            self.skipTest("DataSetBicentenario.xlsx no está presente en el entorno.")

        grafo, escenarios = cargar_red_y_escenarios(ARCHIVO_DATASET_DEFECTO)
        extrema = next(e for e in escenarios if e.nombre == "Extreme rain")
        sim = SimuladorRed(grafo)
        historial = sim.ejecutar(extrema, duracion_min=60, intervalo_min=1)
        self.assertEqual(len(historial), 60)

        demandas_p43: list[float] = []
        excesos_p43: list[float] = []
        for estado in historial:
            for est in estado.estados_tuberias.values():
                self.assertGreaterEqual(est.utilizacion_pct, 0.0)
                self.assertLessEqual(est.utilizacion_pct, 100.0)
                self.assertLessEqual(est.caudal_m3s, est.capacidad_max_m3s + 1e-9)

            p43 = estado.estados_tuberias["P43"]
            self.assertAlmostEqual(p43.utilizacion_pct, 100.0, places=9)
            self.assertTrue(p43.en_sobrecarga)
            demandas_p43.append(p43.caudal_demanda_m3s)
            excesos_p43.append(p43.exceso_m3s)

        # La demanda instantánea y el exceso NO acumulan el backlog minuto a minuto.
        self.assertLess(max(demandas_p43) - min(demandas_p43), 1e-9)
        self.assertLess(max(excesos_p43) - min(excesos_p43), 1e-9)
        self.assertAlmostEqual(demandas_p43[0], 10.11225, places=4)

        ok_masa, error = sim.verificar_conservacion_masa()
        self.assertTrue(ok_masa, f"Error de conservación de masa: {error}")
        for estado in historial:
            for volumen in estado.volumen_almacenado_nodos_m3.values():
                self.assertLessEqual(volumen, sim.capacidad_almacenamiento_m3 + 1e-9)

    def test_conservacion_masa_con_rebose_y_tope_de_pozo(self) -> None:
        """P0.2: el pozo tiene tope, rebosa y la masa sigue cuadrando."""
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=1.0))
        grafo.agregar_nodo("M1", NodoRed(id="M1", tipo=TipoNodo.MANHOLE))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "M1", _tuberia("P1", "S1", "M1", 60.0, 0.05))
        grafo.agregar_arista("P2", "M1", "T1", _tuberia("P2", "M1", "T1", 60.0, 0.01))

        escenario = EscenarioLluvia(
            id="E_REBOSE",
            nombre="Rebose",
            intensidades_mm_h=[100.0],
            duracion_min=10,
            intervalo_min=1,
            es_constante=True,
        )
        tope = 0.5
        sim = SimuladorRed(grafo, capacidad_almacenamiento_m3=tope)
        historial = sim.ejecutar(escenario)

        ok_masa, error = sim.verificar_conservacion_masa()
        self.assertTrue(ok_masa, f"Error de conservación de masa con rebose: {error}")
        self.assertGreater(historial.obtener_ultimo().volumen_rebosado_m3, 0.0)
        for estado in historial:
            for volumen in estado.volumen_almacenado_nodos_m3.values():
                self.assertLessEqual(volumen, tope + 1e-9)

    def test_perfil_variable_alineado_por_minuto_real(self) -> None:
        """P0.3: con intervalo 5 el pico del minuto 25 se lee en el bloque correcto."""
        perfil = [0.0] * 60
        perfil[25] = 100.0

        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=1.0))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "T1", _tuberia("P1", "S1", "T1", 60.0, 1.0))

        escenario = EscenarioLluvia(
            id="E_PICO",
            nombre="Pico",
            intensidades_mm_h=perfil,
            duracion_min=60,
            intervalo_min=5,
        )
        sim = SimuladorRed(grafo)
        historial = sim.ejecutar(escenario)

        self.assertEqual(len(historial), 12)
        self.assertAlmostEqual(historial.obtener(0).intensidad_mm_h, 0.0)
        self.assertAlmostEqual(historial.obtener(4).intensidad_mm_h, 0.0)
        self.assertAlmostEqual(historial.obtener(5).intensidad_mm_h, 20.0)
        self.assertAlmostEqual(historial.obtener(6).intensidad_mm_h, 0.0)
        # Solo llovió 1 minuto a 100 mm/h: el volumen total debe ser el correcto.
        self.assertAlmostEqual(
            historial.obtener_ultimo().volumen_ingresado_acumulado_m3,
            calcular_caudal_racional(1.0, 100.0, 1.0) * 60.0,
            places=6,
        )

    def test_num_pasos_cubre_duracion_con_ultimo_paso_parcial(self) -> None:
        """P0.3: 50 min con intervalo 15 => 4 pasos (0, 15, 30, 45) y 50 min reales."""
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=1.0))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "T1", _tuberia("P1", "S1", "T1", 60.0, 1.0))

        escenario = EscenarioLluvia(
            id="E_PASOS",
            nombre="Pasos",
            intensidades_mm_h=[50.0],
            duracion_min=50,
            intervalo_min=15,
            es_constante=True,
        )
        sim = SimuladorRed(grafo)
        historial = sim.ejecutar(escenario)

        self.assertEqual(len(historial), 4)
        self.assertEqual([historial.obtener(i).tiempo_min for i in range(4)], [0, 15, 30, 45])
        esperado = calcular_caudal_racional(1.0, 50.0, 1.0) * 50 * 60.0
        self.assertAlmostEqual(
            historial.obtener_ultimo().volumen_ingresado_acumulado_m3,
            esperado,
            places=6,
        )
        ok_masa, error = sim.verificar_conservacion_masa()
        self.assertTrue(ok_masa, f"Error de conservación de masa: {error}")

    def test_progreso_frente_avanza_con_el_tiempo_de_transito(self) -> None:
        """Animación: 180 m a 1 m/s = 3 pasos; el frente pasa por 1/3, 2/3 y 1.0."""
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=1.0))
        grafo.agregar_nodo("M1", NodoRed(id="M1", tipo=TipoNodo.MANHOLE))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        # P0 tarda 1 paso en llevar el agua a M1; P1 tarda 3 pasos en llegar a T1.
        grafo.agregar_arista("P0", "S1", "M1", _tuberia("P0", "S1", "M1", 60.0, 1.0))
        grafo.agregar_arista("P1", "M1", "T1", _tuberia("P1", "M1", "T1", 180.0, 1.0))

        escenario = EscenarioLluvia(
            id="E_FRENTE",
            nombre="Frente",
            intensidades_mm_h=[100.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            duracion_min=6,
            intervalo_min=1,
        )
        sim = SimuladorRed(grafo)
        sim.ejecutar(escenario)
        progreso = [
            sim.obtener_estado(i).estados_tuberias["P1"].progreso_frente for i in range(6)
        ]

        self.assertAlmostEqual(progreso[0], 0.0)
        self.assertGreater(progreso[1], 0.0)
        self.assertLess(progreso[1], 1.0)
        self.assertGreater(progreso[2], progreso[1])
        self.assertLess(progreso[2], 1.0)
        self.assertAlmostEqual(progreso[3], 1.0)
        self.assertAlmostEqual(progreso[4], 1.0)
        self.assertAlmostEqual(progreso[5], 0.0)

    def test_paso_parcial_final_no_duplica_sobrecargas(self) -> None:
        """62 min con intervalo 5: el paso parcial 60-62 no debe disparar sobrecargas falsas."""
        from config import ARCHIVO_DATASET_DEFECTO
        from servicios.cargador_datos import cargar_red_y_escenarios

        if not ARCHIVO_DATASET_DEFECTO.exists():
            self.skipTest("DataSetBicentenario.xlsx no está presente.")

        grafo, escenarios = cargar_red_y_escenarios(ARCHIVO_DATASET_DEFECTO)
        moderate = escenarios[2]
        for intervalo in (3, 4, 5):
            sim = SimuladorRed(grafo)
            hist = sim.ejecutar(moderate, duracion_min=62, intervalo_min=intervalo)
            penultimo = hist.obtener(len(hist) - 2)
            ultimo = hist.obtener_ultimo()
            sob_pen = sum(1 for e in penultimo.estados_tuberias.values() if e.en_sobrecarga)
            sob_ult = sum(1 for e in ultimo.estados_tuberias.values() if e.en_sobrecarga)
            # Con lluvia constante, el último paso no puede casi duplicar las sobrecargas del anterior.
            self.assertLessEqual(sob_ult, sob_pen + 2, f"intervalo={intervalo}: {sob_pen} -> {sob_ult}")
            ok_masa, error = sim.verificar_conservacion_masa()
            self.assertTrue(ok_masa, f"intervalo={intervalo}: error de masa {error}")

    def test_corte_de_lluvia_permite_el_vaciado_de_la_red(self) -> None:
        """La lluvia cesa en el minuto 15 y la red sigue drenando hasta vaciarse."""
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=1.0))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "T1", _tuberia("P1", "S1", "T1", 60.0, 0.05))

        escenario = EscenarioLluvia(
            id="E_CORTE",
            nombre="Corte",
            intensidades_mm_h=[100.0],
            duracion_min=60,
            intervalo_min=1,
            es_constante=True,
        )
        sim = SimuladorRed(grafo)
        historial = sim.ejecutar(
            escenario,
            duracion_min=60,
            intervalo_min=1,
            duracion_lluvia_min=15,
        )

        self.assertEqual(len(historial), 60)
        for indice in range(15):
            self.assertAlmostEqual(historial.obtener(indice).intensidad_mm_h, 100.0)
        for indice in range(15, 60):
            self.assertAlmostEqual(historial.obtener(indice).intensidad_mm_h, 0.0)

        self.assertGreater(historial.obtener(14).estados_tuberias["P1"].utilizacion_pct, 0.0)
        self.assertAlmostEqual(historial.obtener(59).estados_tuberias["P1"].utilizacion_pct, 0.0)
        self.assertLess(
            historial.obtener(40).estados_tuberias["P1"].utilizacion_pct,
            historial.obtener(15).estados_tuberias["P1"].utilizacion_pct,
        )
        self.assertGreater(historial.obtener(15).volumen_almacenado_total_m3, 0.0)
        self.assertLess(
            historial.obtener(50).volumen_almacenado_total_m3,
            historial.obtener(15).volumen_almacenado_total_m3,
        )
        self.assertAlmostEqual(
            historial.obtener_ultimo().volumen_ingresado_acumulado_m3,
            calcular_caudal_racional(1.0, 100.0, 1.0) * 15 * 60.0,
            places=6,
        )

        ok_masa, error = sim.verificar_conservacion_masa()
        self.assertTrue(ok_masa, f"Error de conservación de masa tras el corte: {error}")

        with self.assertRaises(ValueError):
            sim.ejecutar(escenario, duracion_lluvia_min=-1)

    def test_corte_de_lluvia_parcial_con_intervalo_mayor(self) -> None:
        """Intervalo [10, 15) con corte en 12 y 10 mm/h => 4 mm/h efectivos."""
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=1.0))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "T1", _tuberia("P1", "S1", "T1", 60.0, 1.0))

        escenario = EscenarioLluvia(
            id="E_PARCIAL",
            nombre="Parcial",
            intensidades_mm_h=[10.0],
            duracion_min=25,
            intervalo_min=5,
            es_constante=True,
        )
        sim = SimuladorRed(grafo)
        historial = sim.ejecutar(
            escenario,
            duracion_min=25,
            intervalo_min=5,
            duracion_lluvia_min=12,
        )

        self.assertEqual(len(historial), 5)
        self.assertAlmostEqual(historial.obtener(0).intensidad_mm_h, 10.0)
        self.assertAlmostEqual(historial.obtener(1).intensidad_mm_h, 10.0)
        self.assertAlmostEqual(historial.obtener(2).intensidad_mm_h, 4.0)
        self.assertAlmostEqual(historial.obtener(3).intensidad_mm_h, 0.0)
        self.assertAlmostEqual(historial.obtener(4).intensidad_mm_h, 0.0)
        ok_masa, error = sim.verificar_conservacion_masa()
        self.assertTrue(ok_masa, f"Error de conservación de masa: {error}")

    def test_duracion_lluvia_none_conserva_el_comportamiento(self) -> None:
        """Con duracion_lluvia_min=None (o mayor que la simulación) nada cambia."""
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=1.0))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "T1", _tuberia("P1", "S1", "T1", 60.0, 1.0))

        escenario = EscenarioLluvia(
            id="E_COMPAT",
            nombre="Compatibilidad",
            intensidades_mm_h=[100.0],
            duracion_min=20,
            intervalo_min=1,
            es_constante=True,
        )
        historial_base = SimuladorRed(grafo).ejecutar(escenario)
        historial_none = SimuladorRed(grafo).ejecutar(escenario, duracion_lluvia_min=None)
        historial_largo = SimuladorRed(grafo).ejecutar(escenario, duracion_lluvia_min=999)

        self.assertEqual(len(historial_base), len(historial_none))
        self.assertEqual(len(historial_base), len(historial_largo))
        for base, sin_corte, corte_largo in zip(historial_base, historial_none, historial_largo):
            self.assertEqual(base.estados_tuberias, sin_corte.estados_tuberias)
            self.assertEqual(base.estados_tuberias, corte_largo.estados_tuberias)
            self.assertAlmostEqual(
                base.volumen_ingresado_acumulado_m3,
                sin_corte.volumen_ingresado_acumulado_m3,
            )
            self.assertAlmostEqual(
                base.volumen_ingresado_acumulado_m3,
                corte_largo.volumen_ingresado_acumulado_m3,
            )

    def test_demanda_no_cero_durante_vaciado_e_invariantes(self) -> None:
        """Q_dem >= Q_trans en todo instante; al vaciar P36, Q_dem = Q_trans."""
        from config import ARCHIVO_DATASET_DEFECTO
        from servicios.cargador_datos import cargar_red_y_escenarios

        if not ARCHIVO_DATASET_DEFECTO.exists():
            self.skipTest("DataSetBicentenario.xlsx no está presente.")

        grafo, escenarios = cargar_red_y_escenarios(ARCHIVO_DATASET_DEFECTO)
        extrema = next(e for e in escenarios if e.nombre == "Extreme rain")
        sim = SimuladorRed(grafo)
        historial = sim.ejecutar(
            extrema,
            duracion_min=60,
            intervalo_min=1,
            duracion_lluvia_min=20,
        )

        for estado in historial:
            for est in estado.estados_tuberias.values():
                self.assertLessEqual(est.caudal_m3s, est.caudal_demanda_m3s + 1e-12)
                self.assertLessEqual(est.caudal_m3s, est.capacidad_max_m3s + 1e-12)
                self.assertGreaterEqual(est.utilizacion_pct, 0.0)
                self.assertLessEqual(est.utilizacion_pct, 100.0)
                if est.caudal_m3s > 0.0:
                    self.assertGreater(est.caudal_demanda_m3s, 0.0)

        p36 = historial.obtener(21).estados_tuberias["P36"]
        self.assertGreater(p36.caudal_m3s, 0.0)
        self.assertAlmostEqual(p36.caudal_demanda_m3s, p36.caudal_m3s, places=12)
        self.assertFalse(p36.en_sobrecarga)
        self.assertAlmostEqual(p36.utilizacion_pct, 100.0, places=9)

        ok_masa, error = sim.verificar_conservacion_masa()
        self.assertTrue(ok_masa, f"Error de conservación de masa: {error}")

    def test_capacidades_distintas_pozo_fuente_e_inspeccion(self) -> None:
        """SOURCE almacena hasta 30 m³ y MANHOLE hasta 5 m³, sin superarlos."""
        from config import CAPACIDAD_POZO_FUENTE_M3, CAPACIDAD_POZO_INSPECCION_M3

        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=1.0))
        grafo.agregar_nodo("M1", NodoRed(id="M1", tipo=TipoNodo.MANHOLE))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "M1", _tuberia("P1", "S1", "M1", 60.0, 0.01))
        grafo.agregar_arista("P2", "M1", "T1", _tuberia("P2", "M1", "T1", 60.0, 0.005))

        escenario = EscenarioLluvia(
            id="E_CAPACIDADES",
            nombre="Capacidades",
            intensidades_mm_h=[100.0],
            duracion_min=30,
            intervalo_min=1,
            es_constante=True,
        )
        sim = SimuladorRed(grafo)
        historial = sim.ejecutar(escenario)

        max_fuente = max(e.volumen_almacenado_nodos_m3["S1"] for e in historial)
        max_inspeccion = max(e.volumen_almacenado_nodos_m3["M1"] for e in historial)

        self.assertLessEqual(max_fuente, CAPACIDAD_POZO_FUENTE_M3 + 1e-9)
        self.assertLessEqual(max_inspeccion, CAPACIDAD_POZO_INSPECCION_M3 + 1e-9)
        self.assertGreater(max_fuente, CAPACIDAD_POZO_FUENTE_M3 - 1e-6)
        self.assertGreater(max_inspeccion, CAPACIDAD_POZO_INSPECCION_M3 - 1e-6)
        self.assertGreater(max_fuente, max_inspeccion)
        ok_masa, error = sim.verificar_conservacion_masa()
        self.assertTrue(ok_masa, f"Error de conservación de masa: {error}")

    def test_empozado_retorna_y_se_vacia_progresivamente(self) -> None:
        """Tras cortar la lluvia, el charco y luego el pozo se vacían; masa exacta."""
        grafo = GrafoDirigido()
        grafo.agregar_nodo("S1", NodoRed(id="S1", tipo=TipoNodo.SOURCE, area_drenaje_ha=1.0, coef_escorrentia=1.0))
        grafo.agregar_nodo("T1", NodoRed(id="T1", tipo=TipoNodo.SINK))
        grafo.agregar_arista("P1", "S1", "T1", _tuberia("P1", "S1", "T1", 60.0, 0.05))

        escenario = EscenarioLluvia(
            id="E_EMPOZADO",
            nombre="Empozado",
            intensidades_mm_h=[100.0],
            duracion_min=60,
            intervalo_min=1,
            es_constante=True,
        )
        sim = SimuladorRed(grafo)
        historial = sim.ejecutar(
            escenario,
            duracion_min=60,
            intervalo_min=1,
            duracion_lluvia_min=20,
        )

        empozado = [estado.volumen_empozado_m3 for estado in historial]
        pozo = [estado.volumen_almacenado_total_m3 for estado in historial]

        self.assertGreater(max(empozado), 0.0)
        self.assertGreater(pozo[20], 0.0)
        for indice in range(20, 59):
            self.assertLessEqual(
                empozado[indice + 1],
                empozado[indice] + 1e-9,
                f"El empozado aumentó en t={indice + 1}",
            )
        self.assertLess(pozo[59], pozo[20])
        self.assertAlmostEqual(empozado[59], 0.0, places=6)
        self.assertAlmostEqual(pozo[59], 0.0, places=6)

        for estado in historial:
            total_sistema = (
                estado.volumen_en_transito_m3
                + estado.volumen_almacenado_total_m3
                + estado.volumen_empozado_m3
                + estado.volumen_rebosado_m3
                + estado.volumen_descargado_acumulado_m3
            )
            self.assertLess(
                abs(total_sistema - estado.volumen_ingresado_acumulado_m3),
                1e-6,
                f"Error de masa en t={estado.tiempo_min}",
            )


if __name__ == "__main__":
    unittest.main()
