"""Algoritmos de recorrido (BFS, DFS) y reconstrucción de caminos usando estructuras propias."""

from estructuras.cola import Cola
from estructuras.grafo import GrafoDirigido
from estructuras.pila import Pila
from estructuras.tabla_hash import TablaHash


def bfs(grafo: GrafoDirigido, nodo_inicio: str) -> list[str]:
    """Recorrido en amplitud (Breadth-First Search) usando Cola y TablaHash propias."""
    if not grafo.contiene_nodo(nodo_inicio):
        raise KeyError(f"El nodo inicial '{nodo_inicio}' no existe en el grafo.")

    visitados: TablaHash[str, bool] = TablaHash()
    cola: Cola[str] = Cola()
    orden: list[str] = []

    visitados.insertar(nodo_inicio, True)
    cola.encolar(nodo_inicio)

    while not cola.esta_vacia():
        actual = cola.desencolar()
        orden.append(actual)

        for vecino in grafo.obtener_vecinos(actual):
            if not visitados.contiene(vecino):
                visitados.insertar(vecino, True)
                cola.encolar(vecino)

    return orden


def dfs(grafo: GrafoDirigido, nodo_inicio: str) -> list[str]:
    """Recorrido en profundidad (Depth-First Search) iterativo usando Pila y TablaHash propias."""
    if not grafo.contiene_nodo(nodo_inicio):
        raise KeyError(f"El nodo inicial '{nodo_inicio}' no existe en el grafo.")

    visitados: TablaHash[str, bool] = TablaHash()
    pila: Pila[str] = Pila()
    orden: list[str] = []

    pila.apilar(nodo_inicio)

    while not pila.esta_vacia():
        actual = pila.desapilar()
        if visitados.contiene(actual):
            continue

        visitados.insertar(actual, True)
        orden.append(actual)

        # Se apilan en orden inverso para visitar primero el primer vecino de la lista de adyacencia
        vecinos = grafo.obtener_vecinos(actual)
        for vecino in reversed(vecinos):
            if not visitados.contiene(vecino):
                pila.apilar(vecino)

    return orden


def reconstruir_camino(grafo: GrafoDirigido, origen: str, destino: str) -> list[str]:
    """Encuentra un camino dirigido mínimo en saltos entre origen y destino.

    Usa Cola para BFS, TablaHash para almacenar predecesores y Pila para reconstruir el camino.
    Retorna lista vacía si no existe camino dirigido.
    """
    if not grafo.contiene_nodo(origen):
        raise KeyError(f"El nodo origen '{origen}' no existe en el grafo.")
    if not grafo.contiene_nodo(destino):
        raise KeyError(f"El nodo destino '{destino}' no existe en el grafo.")

    if origen == destino:
        return [origen]

    visitados: TablaHash[str, bool] = TablaHash()
    predecesores: TablaHash[str, str] = TablaHash()
    cola: Cola[str] = Cola()

    visitados.insertar(origen, True)
    cola.encolar(origen)
    encontrado = False

    while not cola.esta_vacia():
        actual = cola.desencolar()
        if actual == destino:
            encontrado = True
            break

        for vecino in grafo.obtener_vecinos(actual):
            if not visitados.contiene(vecino):
                visitados.insertar(vecino, True)
                predecesores.insertar(vecino, actual)
                cola.encolar(vecino)

    if not encontrado:
        return []

    # Reconstrucción del camino de atrás hacia adelante usando nuestra Pila propia
    pila_camino: Pila[str] = Pila()
    cursor: str | None = destino
    while cursor is not None:
        pila_camino.apilar(cursor)
        if cursor == origen:
            break
        cursor = predecesores.obtener(cursor)

    camino: list[str] = []
    while not pila_camino.esta_vacia():
        camino.append(pila_camino.desapilar())

    return camino
