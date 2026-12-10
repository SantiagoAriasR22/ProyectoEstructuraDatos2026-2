from __future__ import annotations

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

#esta funcion se encarga de recibir un texto y lo convierte a minusculas, le quita los espacios de los extremos
#y elimina las tildes y caracteres especiales para que el nombre de la columna sea mas facil de manejar
def _normalizar_texto(texto: str) -> str:
    sin_tildes = "".join( c for c in unicodedata.normalize("NFD", str(texto)) if unicodedata.category(c) != "Mn")
    return sin_tildes.strip().lower().replace(" ", "_")


#Obtiene el valor de una columna de la fila y valida que no venga vacio
def _buscar_columna(fila: dict[str, Any], columna: str, contexto: str, obligatoria: bool = True) -> Any:
    #Busca el valor de la columna en el diccionario de la fila (devuelve None si no existe)
    valor = fila.get(columna)
    #Si el valor existe y no son solo espacios en blanco, lo retorna
    if valor is not None and str(valor).strip() != "":
        return valor
    #Si la columna es obligatoria y vino vacia, lanza un error indicando hoja y fila
    if obligatoria:
        raise ErrorCargaDatos(f"Falta el valor obligatorio '{columna}' en {contexto}.")
    #Si no era obligatoria, simplemente retorna None
    return None


#Convierte un valor del Excel a numero decimal (float), quitando unidades y validando su rango minimo
def _parsear_float(
    valor: Any,
    campo: str,
    contexto: str,
    minimo: float | None = None,
    estricto: bool = False,
) -> float:
    #Convierte el valor a texto y elimina espacios al inicio y al final
    texto = str(valor).strip()
    #Quita sufijos de unidades al final del texto (ej. '10 mm/h', '120 m', '0.5 m3/s')
    texto_limpio = re.sub(r"\s*(mm/h|m3/s|m³/s|m/m|m/s|ha|m)\s*$", "", texto, flags=re.IGNORECASE)
    #Intenta convertir el texto limpio a float (cambiando coma decimal por punto)
    try:
        num = float(texto_limpio.replace(",", "."))
    except (TypeError, ValueError) as exc:
        #Si no es un numero valido, lanza ErrorCargaDatos indicando el campo y la fila
        raise ErrorCargaDatos(f"Valor numérico inválido en '{campo}' ({contexto}): '{valor}'") from exc

    #Si se definio un limite minimo, valida que el numero cumpla la restriccion
    if minimo is not None:
        #Si estricto es True, el numero debe ser estrictamente mayor al minimo (> minimo)
        if estricto and num <= minimo:
            raise ErrorCargaDatos(
                f"El campo '{campo}' en {contexto} debe ser mayor que {minimo} (recibido: {num})."
            )
        #Si estricto es False, el numero puede ser mayor o igual al minimo (>= minimo)
        if not estricto and num < minimo:
            raise ErrorCargaDatos(
                f"El campo '{campo}' en {contexto} no puede ser menor que {minimo} (recibido: {num})."
            )
    #Retorna el numero ya convertido y validado
    return num


def _leer_hojas_excel(ruta: Path) -> dict[str, list[dict[str, Any]]]:
    
    #Comprueba que el archivo exista
    if not ruta.exists():
        raise ErrorCargaDatos(f"No se encontró el archivo Excel: {ruta}")
    try:
        import openpyxl  
    except ImportError as exc:
        raise ErrorCargaDatos(
            "Para leer archivos .xlsx necesitas instalar openpyxl: pip install openpyxl"
        ) from exc

    #En esta linea se abre el archivo y el parametro true, sirve para que openpyxl lea el resultado numerico ya calculado de las celdas
    #es decir, si hay una formula en una celda, openpyxl no leera la formula, sino el resultado de la formula
    libro = openpyxl.load_workbook(ruta, data_only=True)

    #Se crea el diccionario vacio 
    #donde el diccionario principal va a guardar una lista de diccionarios
    #el diccionario principal tiene como clave el nombre de la hoja y como valor la lista de diccionarios
    #luego, cada posicion de la lista es un diccionario que representa una fila de la hoja
    #cada diccionario tiene como clave el nombre de la columna y como valor el valor de la celda
    hojas: dict[str, list[dict[str, Any]]] = {}

    #Se recorren todas las hojas del libro
    for nombre_hoja in libro.sheetnames:
        #Esta linea abre la hoja/pestaña especifica del excel
        ws = libro[nombre_hoja]
        #Esta linea lee la hoja fila por fila y extrae los valores de las celdas de una fila especifica
        #en forma de tupla (1, "C", 0.05, p1, none) por poner un ejemplo
        filas_crudas = list(ws.iter_rows(values_only=True))

        #si la hoja esta totalmente vacia pasa a la siguiente hoja
        if not filas_crudas:
            hojas[_normalizar_texto(nombre_hoja)] = []
            continue

        encabezados = []
        #Este for se encarga de recorrer unicamente la primera fila de cada hoja
        #la cual corresponde a los titulos de cada columna
        for h in filas_crudas[0]:      
            #si la celda tiene algun titulo, lo pone todo en minuscula y sin espacios   
            if h is not None:             
                encabezados.append(_normalizar_texto(h))   
            #si la celda no tiene ningun titulo, se deja como un string vacio
            else:                          
                encabezados.append("")

        #aca se crea la lista vacia donde se van a ir asignando los diccionarios de cada fila
        filas: list[dict[str, Any]] = []
        #Este for recorre desde la fila 1 hasta el final de la hoja, sin incluir la fila 0 de los encabezados
        for row in filas_crudas[1:]:
            #Si todas las celdas de la fila estan vacias o al quitarle espacios queda vacia, salta a la siguiente fila
            if all(celda is None or str(celda).strip() == "" for celda in row):
                continue

            #Se crea un diccionario vacio para la fila que se esta leyendo en ese momento
            fila_dict = {}
            #esta pequeña validacion sirve para evitar que en caso de que haya menos datos que columnas
            #el programa no se caiga al intentar acceder a un indice que no existe
            limite = min(len(encabezados), len(row))
            #recorre cada celda de la fila desde 0 hasta el limite-1
            for i in range(limite):       
                #valida que el titulo de la columna no este vacio             
                if encabezados[i]:         
                    #si el titulo no esta vacio, se agrega el diccionario con el titulo de la columna y el valor de la celda
                    fila_dict[encabezados[i]] = row[i] 
            #cuando se terminan de recorrer todas las celdas de la fila, se guarda el diccionario en la lista        
            filas.append(fila_dict)
        #despues de haber recorrido todas las filas de la hoja, se agrega el diccionario con el nombre de la hoja y la lista de diccionarios
        hojas[_normalizar_texto(nombre_hoja)] = filas
    return hojas

def _es_fila_resumen_o_nota_tuberia(fila: dict[str, Any]) -> bool:
    """Detecta filas de totales o notas al pie en la hoja Pipe(s) de Excel."""
    pid = _buscar_columna(fila, "pipe", "", obligatoria=False)
    qmax = _buscar_columna(fila, "q", "", obligatoria=False)
    return pid is None and qmax is None

def _construir_desde_tablas(
    filas_sources: list[dict[str, Any]],
    filas_sinks: list[dict[str, Any]],
    filas_pipes: list[dict[str, Any]],
    filas_basins: list[dict[str, Any]] | None = None,
    filas_escenarios: list[dict[str, Any]] | None = None,
) -> tuple[GrafoDirigido, list[EscenarioLluvia]]:
    
    #se crea el grafo dirigido vacio
    grafo = GrafoDirigido()

    # 1. Fuentes (Sources / Alcantarillas)
    #se crea una lista vacia donde se iran guardando los identificadores de todas las fuentes
    fuentes_ids: list[str] = []
    #recorre filas_sources fila por fila y en cada vuelta entrega dos variables
    #fila, el cual es el diccionario de esa fila
    #e i que es el numero real de la fila en excel 
    for i, fila in enumerate(filas_sources, start=2):
        #se arma un texto en caso de que aparezca un error se pueda saber en que fila y hoja ocurrio
        ctx = f"Sources fila {i}"
        #se busca la clave nodes(s) dentro del diccionario fila y se obtiene su valor
        nid = str(_buscar_columna(fila, "node(s)", ctx)).strip()

        #pregunta si ya existe el nodo, si no existe crea el objeto nodoRed con tipo SOURCE y lo agrega al grafo
        if not grafo.contiene_nodo(nid):
            grafo.agregar_nodo(nid, NodoRed(id=nid, tipo=TipoNodo.SOURCE))
        #pregunta si el nodo no esta en la lista de fuentes, si no esta lo agrega
        if nid not in fuentes_ids:
            fuentes_ids.append(nid)

    # 2. Sumideros (Sinks / PTAR Punta Canoa)

    #recorre filas_sinks fila por fila y en cada vuelta entrega dos variables
    #fila, el cual es el diccionario de esa fila
    #e i que es el numero real de la fila en excel
    for i, fila in enumerate(filas_sinks, start=2):
        #se arma un texto en caso de que aparezca un error se pueda saber en que fila y hoja ocurrio
        ctx = f"Sinks fila {i}"
        #se busca la clave nodes(s) dentro del diccionario fila y se obtiene su valor
        nid = str(_buscar_columna(fila, "node(s)", ctx)).strip()

        #pregunta si ya existe el nodo, si no existe crea el objeto nodoRed con tipo SINK y lo agrega al grafo
        if not grafo.contiene_nodo(nid):
            grafo.agregar_nodo(nid, NodoRed(id=nid, tipo=TipoNodo.SINK))

    # 3. Tuberías (Pipes) — omite filas de totales/notas al pie sin ID de tubería ni Q

    #primero valida de que la lista de pipes no haya llegado totalmente vacia, si es asi lanza un error
    if not filas_pipes:
        raise ErrorCargaDatos("La tabla de tuberías (Pipes) no contiene registros.")

    #se inicializa un contador para saber a ciencia cierta cuantas tuberias se pudieron cargar
    tuberias_cargadas = 0

    #recorre filas_pipes fila por fila y en cada vuelta entrega dos variables
    #fila, el cual es el diccionario de esa fila
    #e i que es el numero real de la fila en excel
    for i, fila in enumerate(filas_pipes, start=2):
        #esta funcion es util ya que en el excel hay filas sueltas de resumen o notas, las cuales no tienen los datos completos
        #entonces si detecta una de esas lineas la salta para que no de error al momento de crear la tuberia
        if _es_fila_resumen_o_nota_tuberia(fila):
            continue
        
        #se arma un texto en caso de que aparezca un error se pueda saber en que fila de la hoja pipes ocurrio
        ctx = f"Pipes fila {i}"
        #se extrae el ID de la tuberia
        pid = str(_buscar_columna(fila, "pipe", ctx)).strip()
        #se extrae el nodo de origen
        origen = str(_buscar_columna(fila, "from(i)", ctx)).strip()
        #se extrae el nodo de destino
        destino = str(_buscar_columna(fila, "to(i)", ctx)).strip()

        #se extrae y valida la longitud en metros (debe ser mayor que 0)
        longitud = _parsear_float(
            _buscar_columna(fila, "lenght_(m)", ctx),
            "longitud", ctx, minimo=0.0, estricto=True,
        )
        #se extrae y valida el diametro en metros (debe ser mayor que 0)
        diametro = _parsear_float(
            _buscar_columna(fila, "⌀_(m)", ctx),
            "diametro", ctx, minimo=0.0, estricto=True,
        )
        #se extrae y valida la pendiente (puede ser 0 o mayor)
        pendiente = _parsear_float(
            _buscar_columna(fila, "s", ctx),
            "pendiente", ctx, minimo=0.0, estricto=False,
        )
        #se extrae y valida el coeficiente de rugosidad de Manning (debe ser mayor que 0)
        manning = _parsear_float(
            _buscar_columna(fila, "n", ctx),
            "manning", ctx, minimo=0.0, estricto=True,
        )
        #se extrae y valida la capacidad maxima Qmax en m3/s (debe ser mayor que 0)
        qmax = _parsear_float(
            _buscar_columna(fila, "q", ctx),
            "capacidad_max", ctx, minimo=0.0, estricto=True,
        )

        #si el nodo origen o destino no existian aun (no eran fuente ni sumidero), se crean como pozos intermedios (MANHOLE)
        if not grafo.contiene_nodo(origen):
            grafo.agregar_nodo(origen, NodoRed(id=origen, tipo=TipoNodo.MANHOLE))
        if not grafo.contiene_nodo(destino):
            grafo.agregar_nodo(destino, NodoRed(id=destino, tipo=TipoNodo.MANHOLE))

        #se crea el objeto Tuberia con todos sus atributos geometricos e hidraulicos
        tuberia = Tuberia(
            id=pid,
            origen=origen,
            destino=destino,
            longitud_m=longitud,
            diametro_m=diametro,
            pendiente=pendiente,
            rugosidad_manning=manning,
            capacidad_max_m3s=qmax,
        )
        #se registra la tuberia como arista dirigida en el grafo y se aumenta el contador
        try:
            grafo.agregar_arista(pid, origen, destino, tuberia)
            tuberias_cargadas += 1
        except (ValueError, KeyError) as exc:
            #si el ID de tuberia estaba repetido o falto algun nodo, lanza error controlado
            raise ErrorCargaDatos(f"Error al registrar tubería '{pid}' ({ctx}): {exc}") from exc

    #si al terminar de recorrer la hoja no se cargo ninguna tuberia valida, lanza error
    if tuberias_cargadas == 0:
        raise ErrorCargaDatos("No se encontraron registros válidos de tuberías en la tabla Pipes.")

    #recorre todos los nodos ya cargados para asignarles sus coordenadas (x, y) del plano del Anexo 2
    for nid in grafo.obtener_todos_los_nodos():
        #obtiene el objeto NodoRed correspondiente a ese identificador
        nodo: NodoRed = grafo.obtener_nodo(nid)
        #si el nodo no tiene coordenadas y su ID esta en COORDENADAS_ANEXO2, se le asignan x e y para dibujarlo en el mapa
        if (nodo.x is None or nodo.y is None) and nid in COORDENADAS_ANEXO2:
            nodo.x, nodo.y = COORDENADAS_ANEXO2[nid]

    # 5. Áreas de drenaje (Drainage Basin): por nodo fuente o global para toda la cuenca

    #verifica si el Excel trajo registros en la hoja Drainage Basin
    if filas_basins:
        #recorre cada fila de la hoja de cuenca, empezando en la fila 2
        for i, fila in enumerate(filas_basins, start=2):
            ctx = f"Drainage Basin fila {i}"
            #extrae y valida el area de drenaje en hectareas, debe ser >= 0
            area = _parsear_float(
                _buscar_columna(fila, "a", ctx),
                "area_ha", ctx, minimo=0.0, estricto=False,
            )
            #extrae y valida el coeficiente de escorrentia C, debe estar entre 0 y 1
            coef_c = _parsear_float(
                _buscar_columna(fila, "c", ctx),
                "coef_escorrentia", ctx, minimo=0.0, estricto=False,
            )
            if coef_c > 1.0:
                raise ErrorCargaDatos(f"El coeficiente de escorrentía C en {ctx} no puede ser mayor a 1.0.")

            #reparte el area total de la cuenca entre todas las fuentes
            if fuentes_ids:
                area_por_fuente = area / len(fuentes_ids)
                for fid in fuentes_ids:
                    nodo_f: NodoRed = grafo.obtener_nodo(fid)
                    nodo_f.area_drenaje_ha = area_por_fuente
                    nodo_f.coef_escorrentia = coef_c

    # 6. Escenarios de precipitación
    #crea la lista vacia donde se guardaran los objetos EscenarioLluvia
    escenarios: list[EscenarioLluvia] = []
    #verifica si el Excel trajo registros en la hoja de escenarios
    if filas_escenarios:
        #recorre cada escenario fila por fila (empezando en la fila 2 de Excel)
        for i, fila in enumerate(filas_escenarios, start=2):
            ctx = f"Precipitation Scenarios fila {i}"
            #obtiene el ID del escenario; si viene como numero le antepone 'E' para dejarlo como 'E1'
            numero_escenario = str(_buscar_columna(fila, "scenario", ctx)).strip()
            eid = f"E{numero_escenario}"

            #obtiene el nombre y descripcion desde la columna 'Condition'
            nombre_raw = _buscar_columna(fila, "condition", ctx, obligatoria=False)
            nombre = str(nombre_raw).strip() if nombre_raw is not None else eid
            descripcion = str(_buscar_columna(fila, "condition", ctx, obligatoria=False) or "").strip()

            #usa la duracion y el intervalo por defecto definidos en config.py (60 min y 1 min)
            duracion = DURACION_DEFECTO_MIN
            intervalo = INTERVALO_DEFECTO_MIN

            #extrae la intensidad de lluvia y la repite para cada minuto de la duracion
            valor_constante = _parsear_float(_buscar_columna(fila, "intensity", ctx), "intensidad", ctx, minimo=0.0)
            intensidades = [valor_constante] * duracion
            es_constante = True

            #crea el objeto EscenarioLluvia y lo agrega a la lista de escenarios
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

    #retorna el grafo ya construido junto con la lista de escenarios de lluvia
    return grafo, escenarios


def cargar_desde_excel(ruta_excel: Path) -> tuple[GrafoDirigido, list[EscenarioLluvia]]:
    #abre el archivo excel y lee todas las hojas
    hojas = _leer_hojas_excel(ruta_excel)

    #Obtiene todos los diccionarios de las hojas
    filas_sources = hojas.get("source(s)")
    filas_sinks = hojas.get("sink(s)")
    filas_pipes = hojas.get("pipe(s)")
    filas_basins = hojas.get("drainage_basin")
    filas_escenarios = hojas.get("precipitation_scenarios")

    #validacion por si existe algun error al cargar las tuberias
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
    )

#Esta funcion se encarga de validar si la ruta existe y si es un archivo Excel
#Todo esto antes de llamar a la funcion que procesa el archivo
def cargar_red_y_escenarios(ruta: Path) -> tuple[GrafoDirigido, list[EscenarioLluvia]]:
    if not ruta.exists():
        raise ErrorCargaDatos(f"La ruta de datos no existe: {ruta}")
    if ruta.is_file() and ruta.suffix.lower() == ".xlsx":
        return cargar_desde_excel(ruta)
    raise ErrorCargaDatos(
        f"Formato no soportado para '{ruta.name}'. Selecciona un archivo Excel (.xlsx)."
    )
