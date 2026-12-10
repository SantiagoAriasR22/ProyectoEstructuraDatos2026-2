from estructuras.cola import Cola
from estructuras.grafo import GrafoDirigido
from estructuras.pila import Pila
from estructuras.tabla_hash import TablaHash


#recorrido en amplitud BFS por niveles usando Cola y TablaHash propias
def bfs(grafo: GrafoDirigido, nodo_inicio: str) -> list[str]:
    if not grafo.contiene_nodo(nodo_inicio):
        raise KeyError(f"El nodo inicial '{nodo_inicio}' no existe en el grafo.")

    #tabla hash para no repetir nodos y cola FIFO para explorar nivel por nivel
    visitados: TablaHash[str, bool] = TablaHash()
    cola: Cola[str] = Cola()
    orden: list[str] = []

    #marca el nodo inicial como visitado y lo mete a la cola
    visitados.insertar(nodo_inicio, True)
    cola.encolar(nodo_inicio)

    #mientras queden nodos pendientes, saca el primero y encola sus vecinos no visitados
    while not cola.esta_vacia():
        actual = cola.desencolar()
        orden.append(actual)

        for vecino in grafo.obtener_vecinos(actual):
            if not visitados.contiene(vecino):
                visitados.insertar(vecino, True)
                cola.encolar(vecino)

    return orden


#recorrido en profundidad DFS iterativo usando Pila y TablaHash propias
def dfs(grafo: GrafoDirigido, nodo_inicio: str) -> list[str]:
    if not grafo.contiene_nodo(nodo_inicio):
        raise KeyError(f"El nodo inicial '{nodo_inicio}' no existe en el grafo.")

    #tabla hash para registrar visitados y pila LIFO para bajar por cada rama
    visitados: TablaHash[str, bool] = TablaHash()
    pila: Pila[str] = Pila()
    orden: list[str] = []

    pila.apilar(nodo_inicio)

    while not pila.esta_vacia():
        #saca el ultimo nodo apilado y lo salta si ya fue visitado antes
        actual = pila.desapilar()
        if visitados.contiene(actual):
            continue

        visitados.insertar(actual, True)
        orden.append(actual)

        #apila los vecinos en orden inverso para visitar primero el primer vecino de la lista de adyacencia
        vecinos = grafo.obtener_vecinos(actual)
        for vecino in reversed(vecinos):
            if not visitados.contiene(vecino):
                pila.apilar(vecino)

    return orden


#encuentra el camino dirigido minimo en saltos entre origen y destino usando BFS, TablaHash y Pila
def reconstruir_camino(grafo: GrafoDirigido, origen: str, destino: str) -> list[str]:
    if not grafo.contiene_nodo(origen):
        raise KeyError(f"El nodo origen '{origen}' no existe en el grafo.")
    if not grafo.contiene_nodo(destino):
        raise KeyError(f"El nodo destino '{destino}' no existe en el grafo.")

    #si origen y destino son el mismo nodo, el camino es solo ese nodo
    if origen == destino:
        return [origen]

    #predecesores guarda desde que nodo se llego por primera vez a cada vecino
    visitados: TablaHash[str, bool] = TablaHash()
    predecesores: TablaHash[str, str] = TablaHash()
    cola: Cola[str] = Cola()

    visitados.insertar(origen, True)
    cola.encolar(origen)
    encontrado = False

    #explora el grafo con BFS hasta dar con el nodo destino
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

    #si nunca se alcanzo el destino, no existe ruta dirigida y retorna lista vacia
    if not encontrado:
        return []

    #retrocede desde el destino hasta el origen usando predecesores y guarda los nodos en la pila
    pila_camino: Pila[str] = Pila()
    cursor: str | None = destino
    while cursor is not None:
        pila_camino.apilar(cursor)
        if cursor == origen:
            break
        cursor = predecesores.obtener(cursor)

    #desapila los nodos para invertir el orden y dejar el camino de origen a destino
    camino: list[str] = []
    while not pila_camino.esta_vacia():
        camino.append(pila_camino.desapilar())

    return camino
