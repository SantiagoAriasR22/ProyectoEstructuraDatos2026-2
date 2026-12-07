"""Carga y validación de archivos de entrada (.csv y .xlsx) para construir el grafo (RF01, RF02)."""

from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path
from typing import Any

from config import COORDENADAS_ANEXO2, DURACION_DEFECTO_MIN, INTERVALO_DEFECTO_MIN
from estructuras.grafo import GrafoDirigido
from modelos.escenario import EscenarioLluvia
from modelos.nodo_red import NodoRed, TipoNodo
from modelos.tuberia import Tuberia


class ErrorCargaDatos(Exception):
    """Error controlado cuando un archivo de entrada falta o tiene datos inválidos."""


def _normalizar_texto(texto: str) -> str:
    """Convierte a minúsculas, quita espacios extremos y elimina tildes."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", str(texto)) if unicodedata.category(c) != "Mn"
    )
    return sin_tildes.strip().lower().replace(" ", "_")


def _buscar_columna(
    fila: dict[str, Any],
    alias: tuple[str, ...],
    contexto: str,
    obligatoria: bool = True,
) -> Any:
    """Busca un valor en una fila normalizada probando múltiples nombres posibles de columna."""
    for nombre in alias:
        if nombre in fila and fila[nombre] is not None and str(fila[nombre]).strip() != "":
            return fila[nombre]
    if obligatoria:
        raise ErrorCargaDatos(
            f"Falta una columna obligatoria en {contexto}. Se esperaba alguno de: {', '.join(alias)}"
        )
    return None


def _parsear_float(
    valor: Any,
    campo: str,
    contexto: str,
    minimo: float | None = None,
    estricto: bool = False,
) -> float:
    """Convierte un valor a float (soporta unidades como '30 mm/h' y coma decimal)."""
    texto = str(valor).strip()
    # Quita sufijos de unidades comunes (ej. '10 mm/h', '120 m', '0.5 m3/s')
    texto_limpio = re.sub(r"\s*(mm/h|m3/s|m³/s|m/m|m/s|ha|m)\s*$", "", texto, flags=re.IGNORECASE)
    try:
        num = float(texto_limpio.replace(",", "."))
    except (TypeError, ValueError) as exc:
        raise ErrorCargaDatos(f"Valor numérico inválido en '{campo}' ({contexto}): '{valor}'") from exc

    if minimo is not None:
        if estricto and num <= minimo:
            raise ErrorCargaDatos(
                f"El campo '{campo}' en {contexto} debe ser mayor que {minimo} (recibido: {num})."
            )
        if not estricto and num < minimo:
            raise ErrorCargaDatos(
                f"El campo '{campo}' en {contexto} no puede ser menor que {minimo} (recibido: {num})."
            )
    return num


def _leer_csv(ruta: Path) -> list[dict[str, str]]:
    """Lee un archivo CSV y retorna una lista de filas con encabezados normalizados."""
    if not ruta.exists():
        raise ErrorCargaDatos(f"No se encontró el archivo requerido: {ruta}")

    with ruta.open("r", encoding="utf-8-sig", newline="") as archivo:
        muestra = archivo.read(2048)
        if not muestra.strip():
            raise ErrorCargaDatos(f"El archivo está vacío: {ruta}")
        archivo.seek(0)
        delimitador = ";" if muestra.count(";") > muestra.count(",") else ","
        lector = csv.DictReader(archivo, delimiter=delimitador)
        if not lector.fieldnames:
            raise ErrorCargaDatos(f"El archivo no contiene encabezados: {ruta}")

        filas: list[dict[str, str]] = []
        for fila in lector:
            fila_norm = {
                _normalizar_texto(k): (v.strip() if isinstance(v, str) else "")
                for k, v in fila.items()
                if k is not None
            }
            if any(v != "" for v in fila_norm.values()):
                filas.append(fila_norm)
        return filas


def _leer_hojas_excel(ruta: Path) -> dict[str, list[dict[str, Any]]]:
    """Lee todas las hojas de un archivo .xlsx usando openpyxl."""
    if not ruta.exists():
        raise ErrorCargaDatos(f"No se encontró el archivo Excel: {ruta}")
    try:
        import openpyxl  # type: ignore[import-untyped]
    except ImportError as exc:
        raise ErrorCargaDatos(
            "Para leer archivos .xlsx necesitas instalar openpyxl: pip install openpyxl"
        ) from exc

    libro = openpyxl.load_workbook(ruta, data_only=True)
    hojas: dict[str, list[dict[str, Any]]] = {}
    for nombre_hoja in libro.sheetnames:
        ws = libro[nombre_hoja]
        filas_crudas = list(ws.iter_rows(values_only=True))
        if not filas_crudas:
            hojas[_normalizar_texto(nombre_hoja)] = []
            continue

        encabezados = [_normalizar_texto(h) if h is not None else "" for h in filas_crudas[0]]
        filas: list[dict[str, Any]] = []
        for row in filas_crudas[1:]:
            if all(celda is None or str(celda).strip() == "" for celda in row):
                continue
            fila_dict = {
                encabezados[i]: row[i]
                for i in range(min(len(encabezados), len(row)))
                if encabezados[i]
            }
            filas.append(fila_dict)
        hojas[_normalizar_texto(nombre_hoja)] = filas
    return hojas


def _buscar_tabla_por_alias(
    tablas: dict[str, list[dict[str, Any]]],
    alias: tuple[str, ...],
) -> list[dict[str, Any]] | None:
    """Busca una hoja o archivo CSV en un diccionario normalizado usando alias."""
    for nombre in alias:
        if nombre in tablas:
            return tablas[nombre]
    return None


def _es_fila_resumen_o_nota_tuberia(fila: dict[str, Any]) -> bool:
    """Detecta filas de totales o notas al pie en la hoja Pipe(s) de Excel."""
    pid = _buscar_columna(fila, ("id", "pipe_id", "tuberia_id", "pipe"), "", obligatoria=False)
    qmax = _buscar_columna(
        fila,
        ("qmax", "capacidad_max", "capacidad_max_m3s", "max_capacity", "capacity", "q"),
        "",
        obligatoria=False,
    )
    return pid is None and qmax is None


def _construir_desde_tablas(
    filas_sources: list[dict[str, Any]],
    filas_sinks: list[dict[str, Any]],
    filas_pipes: list[dict[str, Any]],
    filas_basins: list[dict[str, Any]] | None = None,
    filas_escenarios: list[dict[str, Any]] | None = None,
    filas_nodos: list[dict[str, Any]] | None = None,
) -> tuple[GrafoDirigido, list[EscenarioLluvia]]:
    """Valida los registros y construye el GrafoDirigido propio y los escenarios de lluvia."""
    grafo = GrafoDirigido()

    # 1. Nodos opcionales con coordenadas
    if filas_nodos:
        for i, fila in enumerate(filas_nodos, start=2):
            ctx = f"Nodes fila {i}"
            nid = str(_buscar_columna(fila, ("id", "node_id", "nodo_id", "pozo_id", "node(s)"), ctx)).strip()
            x_raw = _buscar_columna(fila, ("x", "coord_x", "longitud_geo"), ctx, obligatoria=False)
            y_raw = _buscar_columna(fila, ("y", "coord_y", "latitud_geo"), ctx, obligatoria=False)
            x = _parsear_float(x_raw, "x", ctx) if x_raw is not None else None
            y = _parsear_float(y_raw, "y", ctx) if y_raw is not None else None
            if not grafo.contiene_nodo(nid):
                grafo.agregar_nodo(nid, NodoRed(id=nid, tipo=TipoNodo.MANHOLE, x=x, y=y))

    # 2. Fuentes (Sources / Alcantarillas)
    fuentes_ids: list[str] = []
    for i, fila in enumerate(filas_sources, start=2):
        ctx = f"Sources fila {i}"
        nid = str(
            _buscar_columna(fila, ("id", "node(s)", "source_id", "node_id", "nodo_id", "alcantarilla_id"), ctx)
        ).strip()
        x_raw = _buscar_columna(fila, ("x", "coord_x"), ctx, obligatoria=False)
        y_raw = _buscar_columna(fila, ("y", "coord_y"), ctx, obligatoria=False)
        x = _parsear_float(x_raw, "x", ctx) if x_raw is not None else None
        y = _parsear_float(y_raw, "y", ctx) if y_raw is not None else None

        if grafo.contiene_nodo(nid):
            nodo_existente: NodoRed = grafo.obtener_nodo(nid)
            nodo_existente.tipo = TipoNodo.SOURCE
            if x is not None:
                nodo_existente.x = x
            if y is not None:
                nodo_existente.y = y
        else:
            grafo.agregar_nodo(nid, NodoRed(id=nid, tipo=TipoNodo.SOURCE, x=x, y=y))
        if nid not in fuentes_ids:
            fuentes_ids.append(nid)

    # 3. Sumideros (Sinks / PTAR Punta Canoa)
    for i, fila in enumerate(filas_sinks, start=2):
        ctx = f"Sinks fila {i}"
        nid = str(
            _buscar_columna(fila, ("id", "node(s)", "sink_id", "node_id", "nodo_id", "sumidero_id"), ctx)
        ).strip()
        x_raw = _buscar_columna(fila, ("x", "coord_x"), ctx, obligatoria=False)
        y_raw = _buscar_columna(fila, ("y", "coord_y"), ctx, obligatoria=False)
        x = _parsear_float(x_raw, "x", ctx) if x_raw is not None else None
        y = _parsear_float(y_raw, "y", ctx) if y_raw is not None else None

        if grafo.contiene_nodo(nid):
            nodo_existente = grafo.obtener_nodo(nid)
            nodo_existente.tipo = TipoNodo.SINK
            if x is not None:
                nodo_existente.x = x
            if y is not None:
                nodo_existente.y = y
        else:
            grafo.agregar_nodo(nid, NodoRed(id=nid, tipo=TipoNodo.SINK, x=x, y=y))

    # 4. Tuberías (Pipes) — omite filas de totales/notas al pie sin ID de tubería ni Q
    if not filas_pipes:
        raise ErrorCargaDatos("La tabla de tuberías (Pipes) no contiene registros.")

    tuberias_cargadas = 0
    for i, fila in enumerate(filas_pipes, start=2):
        if _es_fila_resumen_o_nota_tuberia(fila):
            continue

        ctx = f"Pipes fila {i}"
        pid = str(_buscar_columna(fila, ("id", "pipe_id", "tuberia_id", "pipe"), ctx)).strip()
        origen = str(
            _buscar_columna(fila, ("from(i)", "from", "origen", "nodo_inicial", "source", "from_node", "u"), ctx)
        ).strip()
        destino = str(
            _buscar_columna(fila, ("to(i)", "to", "destino", "nodo_final", "target", "to_node", "v"), ctx)
        ).strip()

        longitud = _parsear_float(
            _buscar_columna(fila, ("lenght_(m)", "length_(m)", "length", "longitud", "longitud_m", "length_m"), ctx),
            "longitud", ctx, minimo=0.0, estricto=True,
        )
        diametro = _parsear_float(
            _buscar_columna(fila, ("⌀_(m)", "diameter", "diametro", "diametro_m", "diameter_m"), ctx),
            "diametro", ctx, minimo=0.0, estricto=True,
        )
        pendiente = _parsear_float(
            _buscar_columna(fila, ("s", "slope", "pendiente", "pendiente_m_m"), ctx),
            "pendiente", ctx, minimo=0.0, estricto=False,
        )
        manning = _parsear_float(
            _buscar_columna(fila, ("n", "manning", "rugosidad", "coef_manning"), ctx),
            "manning", ctx, minimo=0.0, estricto=True,
        )
        qmax = _parsear_float(
            _buscar_columna(fila, ("qmax", "capacidad_max", "capacidad_max_m3s", "max_capacity", "capacity", "q"), ctx),
            "capacidad_max", ctx, minimo=0.0, estricto=True,
        )
        vel_raw = _buscar_columna(fila, ("velocity", "velocidad", "velocidad_ref", "v_ref"), ctx, obligatoria=False)
        velocidad = _parsear_float(vel_raw, "velocidad", ctx, minimo=0.0, estricto=True) if vel_raw is not None else None

        if not grafo.contiene_nodo(origen):
            grafo.agregar_nodo(origen, NodoRed(id=origen, tipo=TipoNodo.MANHOLE))
        if not grafo.contiene_nodo(destino):
            grafo.agregar_nodo(destino, NodoRed(id=destino, tipo=TipoNodo.MANHOLE))

        tuberia = Tuberia(
            id=pid,
            origen=origen,
            destino=destino,
            longitud_m=longitud,
            diametro_m=diametro,
            pendiente=pendiente,
            rugosidad_manning=manning,
            capacidad_max_m3s=qmax,
            velocidad_ref_ms=velocidad,
        )
        try:
            grafo.agregar_arista(pid, origen, destino, tuberia)
            tuberias_cargadas += 1
        except (ValueError, KeyError) as exc:
            raise ErrorCargaDatos(f"Error al registrar tubería '{pid}' ({ctx}): {exc}") from exc

    if tuberias_cargadas == 0:
        raise ErrorCargaDatos("No se encontraron registros válidos de tuberías en la tabla Pipes.")

    # Coordenadas de respaldo del Anexo 2 para nodos que no traen (x, y) en el archivo
    for nid in grafo.obtener_todos_los_nodos():
        nodo: NodoRed = grafo.obtener_nodo(nid)
        if (nodo.x is None or nodo.y is None) and nid in COORDENADAS_ANEXO2:
            nodo.x, nodo.y = COORDENADAS_ANEXO2[nid]

    # 5. Áreas de drenaje (Drainage Basin): por nodo fuente o global para toda la cuenca
    if filas_basins:
        for i, fila in enumerate(filas_basins, start=2):
            ctx = f"Drainage Basin fila {i}"
            nid_raw = _buscar_columna(
                fila, ("node_id", "nodo_id", "source_id", "alcantarilla_id", "id"), ctx, obligatoria=False
            )
            area = _parsear_float(
                _buscar_columna(fila, ("a", "area", "area_ha", "area_drenaje", "area_drenaje_ha"), ctx),
                "area_ha", ctx, minimo=0.0, estricto=False,
            )
            coef_c = _parsear_float(
                _buscar_columna(fila, ("c", "coef_escorrentia", "runoff_coef", "runoff_coefficient"), ctx),
                "coef_escorrentia", ctx, minimo=0.0, estricto=False,
            )
            if coef_c > 1.0:
                raise ErrorCargaDatos(f"El coeficiente de escorrentía C en {ctx} no puede ser mayor a 1.0 ({coef_c}).")

            if nid_raw is not None:
                nid = str(nid_raw).strip()
                nodo_b = grafo.obtener_nodo(nid)
                if nodo_b is None:
                    raise ErrorCargaDatos(f"El área de drenaje en {ctx} referencia un nodo inexistente: '{nid}'.")
                nodo_b.area_drenaje_ha = area
                nodo_b.coef_escorrentia = coef_c
            elif fuentes_ids:
                # Cuenca global (como en DataSetBicentenario.xlsx: C=0.75, A=388 ha):
                # se distribuye el área total equitativamente entre las alcantarillas fuente.
                area_por_fuente = area / len(fuentes_ids)
                for fid in fuentes_ids:
                    nodo_f: NodoRed = grafo.obtener_nodo(fid)
                    nodo_f.area_drenaje_ha = area_por_fuente
                    nodo_f.coef_escorrentia = coef_c

    # 6. Escenarios de precipitación (Precipitation Scenarios)
    escenarios: list[EscenarioLluvia] = []
    if filas_escenarios:
        for i, fila in enumerate(filas_escenarios, start=2):
            ctx = f"Precipitation Scenarios fila {i}"
            eid_raw = _buscar_columna(fila, ("id", "scenario_id", "escenario_id", "scenario"), ctx, obligatoria=False)
            eid = str(eid_raw).strip() if eid_raw is not None else f"E{i - 1}"
            if eid.isdigit():
                eid = f"E{eid}"

            nombre_raw = _buscar_columna(
                fila, ("name", "nombre", "condition", "condicion", "escenario"), ctx, obligatoria=False
            )
            nombre = str(nombre_raw).strip() if nombre_raw is not None else eid
            descripcion = str(
                _buscar_columna(fila, ("description", "descripcion", "condition", "condicion"), ctx, obligatoria=False)
                or ""
            ).strip()

            dur_raw = _buscar_columna(fila, ("duration", "duracion", "duracion_min", "duration_min"), ctx, obligatoria=False)
            duracion = int(_parsear_float(dur_raw, "duracion_min", ctx, minimo=1.0)) if dur_raw is not None else DURACION_DEFECTO_MIN

            int_raw = _buscar_columna(fila, ("interval", "intervalo", "intervalo_min", "dt"), ctx, obligatoria=False)
            intervalo = int(_parsear_float(int_raw, "intervalo_min", ctx, minimo=1.0)) if int_raw is not None else INTERVALO_DEFECTO_MIN

            perfil_raw = _buscar_columna(
                fila,
                ("intensities", "intensidades", "perfil", "intensity", "intensidad", "intensidad_mm_h", "intensity_mm_h"),
                ctx,
            )
            texto_perfil = str(perfil_raw).strip()
            if "|" in texto_perfil:
                partes = [p for p in texto_perfil.split("|") if p.strip()]
                intensidades = [_parsear_float(p, "intensidad", ctx, minimo=0.0) for p in partes]
                es_constante = False
            else:
                valor_constante = _parsear_float(texto_perfil, "intensidad", ctx, minimo=0.0)
                # El perfil se interpreta minuto a minuto: un valor por minuto
                # de duración. Así el remuestreo temporal del simulador no
                # depende del intervalo elegido en la GUI.
                intensidades = [valor_constante] * max(1, duracion)
                es_constante = True

            escenarios.append(
                EscenarioLluvia(
                    id=eid,
                    nombre=nombre,
                    descripcion=descripcion,
                    intensidades_mm_h=intensidades,
                    duracion_min=duracion,
                    intervalo_min=intervalo,
                    es_constante=es_constante,
                )
            )

    return grafo, escenarios


def cargar_desde_directorio_csv(directorio: Path) -> tuple[GrafoDirigido, list[EscenarioLluvia]]:
    """Carga la red y los escenarios desde archivos CSV ubicados en un directorio."""
    if not directorio.exists() or not directorio.is_dir():
        raise ErrorCargaDatos(f"El directorio de datos CSV no existe: {directorio}")

    tablas: dict[str, list[dict[str, Any]]] = {}
    for archivo_csv in directorio.glob("*.csv"):
        tablas[_normalizar_texto(archivo_csv.stem)] = _leer_csv(archivo_csv)

    filas_sources = _buscar_tabla_por_alias(tablas, ("sources", "source", "fuentes", "alcantarillas"))
    filas_sinks = _buscar_tabla_por_alias(tablas, ("sinks", "sink", "sumideros"))
    filas_pipes = _buscar_tabla_por_alias(tablas, ("pipes", "pipe", "tuberias"))
    filas_basins = _buscar_tabla_por_alias(tablas, ("drainage_basin", "drainage_basins", "basins", "cuencas", "areas_drenaje"))
    filas_escenarios = _buscar_tabla_por_alias(tablas, ("precipitation_scenarios", "scenarios", "escenarios", "lluvia"))
    filas_nodos = _buscar_tabla_por_alias(tablas, ("nodes", "nodos", "pozos", "manholes"))

    if filas_pipes is None:
        raise ErrorCargaDatos(f"No se encontró el archivo CSV de tuberías (pipes.csv / tuberias.csv) en {directorio}")

    return _construir_desde_tablas(
        filas_sources=filas_sources or [],
        filas_sinks=filas_sinks or [],
        filas_pipes=filas_pipes,
        filas_basins=filas_basins,
        filas_escenarios=filas_escenarios,
        filas_nodos=filas_nodos,
    )


def cargar_desde_excel(ruta_excel: Path) -> tuple[GrafoDirigido, list[EscenarioLluvia]]:
    """Carga la red y los escenarios desde un libro Excel (.xlsx) como DataSetBicentenario.xlsx."""
    hojas = _leer_hojas_excel(ruta_excel)

    filas_sources = _buscar_tabla_por_alias(hojas, ("source(s)", "sources", "source", "fuentes"))
    filas_sinks = _buscar_tabla_por_alias(hojas, ("sink(s)", "sinks(s)", "sinks", "sink", "sumideros"))
    filas_pipes = _buscar_tabla_por_alias(hojas, ("pipe(s)", "pipes", "pipe", "tuberias"))
    filas_basins = _buscar_tabla_por_alias(hojas, ("drainage_basin", "drainage_basins", "basins", "areas_drenaje"))
    filas_escenarios = _buscar_tabla_por_alias(hojas, ("precipitation_scenarios", "scenarios", "escenarios"))
    filas_nodos = _buscar_tabla_por_alias(hojas, ("nodes", "nodos", "pozos", "manholes"))

    if filas_pipes is None:
        raise ErrorCargaDatos(
            f"No se encontró la hoja de tuberías ('Pipes' / 'Pipe(s)') en {ruta_excel.name}. "
            f"Hojas encontradas: {', '.join(hojas.keys())}"
        )

    return _construir_desde_tablas(
        filas_sources=filas_sources or [],
        filas_sinks=filas_sinks or [],
        filas_pipes=filas_pipes,
        filas_basins=filas_basins,
        filas_escenarios=filas_escenarios,
        filas_nodos=filas_nodos,
    )


def cargar_red_y_escenarios(ruta: Path) -> tuple[GrafoDirigido, list[EscenarioLluvia]]:
    """Punto de entrada unificado: detecta si la ruta es un .xlsx o una carpeta con .csv."""
    if not ruta.exists():
        raise ErrorCargaDatos(f"La ruta de datos no existe: {ruta}")
    if ruta.is_dir():
        return cargar_desde_directorio_csv(ruta)
    if ruta.suffix.lower() == ".xlsx":
        return cargar_desde_excel(ruta)
    raise ErrorCargaDatos(
        f"Formato no soportado para '{ruta.name}'. Usa una carpeta con archivos .csv o un archivo .xlsx."
    )
