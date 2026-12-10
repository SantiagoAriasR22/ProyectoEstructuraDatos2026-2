#implementacion propia de grafo dirigido usando TablaHash y ListaEnlazada para modelar la red de alcantarillado

from typing import Any

from estructuras.lista_enlazada import ListaEnlazada
from estructuras.tabla_hash import TablaHash


#estructura interna que empaqueta una arista dirigida junto con su id, origen, destino y objeto de datos
class _ConexionArista:

    def __init__(self, arista_id: str, origen: str, destino: str, datos: Any) -> None:
        self.id: str = arista_id
        self.origen: str = origen
        self.destino: str = destino
        self.datos: Any = datos


#grafo dirigido donde los nodos son pozos o alcantarillas y las aristas son las tuberias de la red
class GrafoDirigido:

    #crea cuatro tablas hash propias para nodos, adyacencias de salida, adyacencias de entrada y aristas por id
    def __init__(self) -> None:
        self._nodos: TablaHash[str, Any] = TablaHash()
        self._adyacencia_saliente: TablaHash[str, ListaEnlazada[_ConexionArista]] = TablaHash()
        self._adyacencia_entrante: TablaHash[str, ListaEnlazada[_ConexionArista]] = TablaHash()
        self._aristas: TablaHash[str, _ConexionArista] = TablaHash()

    #registra un nodo nuevo en el grafo y le prepara sus listas de adyacencia vacias
    def agregar_nodo(self, nodo_id: str, datos: Any = None) -> None:
        #verifica que nodo_id no venga vacio
        if not nodo_id:
            raise ValueError("El identificador del nodo no puede estar vacío.")
        #verifica que no exista otro nodo con el mismo id, de ser asi lanza error
        if self._nodos.contiene(nodo_id):
            raise ValueError(f"Ya existe un nodo con identificador '{nodo_id}'.")

        #guarda el objeto en la tabla hash para poder consultarlo despues
        self._nodos.insertar(nodo_id, datos)
        #registra al nodo en la tabla de salidas y le crea su lista enlazada vacia donde se guardaran todas las tuberias que salen de ese nodo
        self._adyacencia_saliente.insertar(nodo_id, ListaEnlazada())
        #registra al nodo en la tabla de entradas y le crea su lista enlazada vacia donde se guardaran todas las tuberias que llegan a ese nodo
        self._adyacencia_entrante.insertar(nodo_id, ListaEnlazada())

    #agrega una arista dirigida desde el nodo origen hacia el nodo destino
    def agregar_arista(
        self,
        arista_id: str,
        origen: str,
        destino: str,
        datos: Any = None,
    ) -> None:
        #verifica que el identificador de la arista no venga vacio
        if not arista_id:
            raise ValueError("El identificador de la arista no puede estar vacío.")
        #verifica que no exista otra arista con el mismo id
        if self._aristas.contiene(arista_id):
            raise ValueError(f"Ya existe una arista con identificador '{arista_id}'.")
        #verifica que tanto el nodo origen como el nodo destino existan en el grafo
        if not self._nodos.contiene(origen):
            raise KeyError(f"El nodo origen '{origen}' no existe en el grafo.")
        if not self._nodos.contiene(destino):
            raise KeyError(f"El nodo destino '{destino}' no existe en el grafo.")

        #crea el objeto de conexion y lo guarda en la tabla hash de aristas para consultarlo en tiempo constante
        conexion = _ConexionArista(arista_id, origen, destino, datos)
        self._aristas.insertar(arista_id, conexion)

        #obtiene la lista enlazada de salidas del origen y la de entradas del destino
        lista_saliente = self._adyacencia_saliente.obtener(origen)
        lista_entrante = self._adyacencia_entrante.obtener(destino)
        assert lista_saliente is not None and lista_entrante is not None
        #agrega la conexion al final de ambas listas de adyacencia
        lista_saliente.agregar_al_final(conexion)
        lista_entrante.agregar_al_final(conexion)

    #retorna True si el identificador de nodo existe en el grafo
    def contiene_nodo(self, nodo_id: str) -> bool:
        return self._nodos.contiene(nodo_id)

    #retorna True si el identificador de arista existe en el grafo
    def contiene_arista(self, arista_id: str) -> bool:
        return self._aristas.contiene(arista_id)

    #consulta un nodo alcantarilla o pozo por su id en tiempo constante promedio
    def obtener_nodo(self, nodo_id: str) -> Any | None:
        return self._nodos.obtener(nodo_id)

    #consulta los datos de una tuberia por su id en tiempo constante promedio
    def obtener_arista(self, arista_id: str) -> Any | None:
        conexion = self._aristas.obtener(arista_id)
        return conexion.datos if conexion is not None else None

    #retorna la lista de tuberias que salen desde el nodo dado
    def obtener_aristas_salientes(self, nodo_id: str) -> list[Any]:
        lista = self._adyacencia_saliente.obtener(nodo_id)
        if lista is None:
            raise KeyError(f"El nodo '{nodo_id}' no existe en el grafo.")
        return [conexion.datos for conexion in lista]

    #retorna la lista de tuberias que llegan al nodo dado para analizar convergencias
    def obtener_aristas_entrantes(self, nodo_id: str) -> list[Any]:
        lista = self._adyacencia_entrante.obtener(nodo_id)
        if lista is None:
            raise KeyError(f"El nodo '{nodo_id}' no existe en el grafo.")
        return [conexion.datos for conexion in lista]

    #retorna los ids de los nodos destino alcanzables directamente desde nodo_id
    def obtener_vecinos(self, nodo_id: str) -> list[str]:
        lista = self._adyacencia_saliente.obtener(nodo_id)
        if lista is None:
            raise KeyError(f"El nodo '{nodo_id}' no existe en el grafo.")
        return [conexion.destino for conexion in lista]

    #retorna todos los ids de nodos registrados en el grafo
    def obtener_todos_los_nodos(self) -> list[str]:
        return self._nodos.claves()

    #retorna todos los objetos de arista o tuberia registrados en el grafo
    def obtener_todas_las_aristas(self) -> list[Any]:
        return [conexion.datos for conexion in self._aristas.valores()]

    #devuelve la cantidad total de nodos del grafo
    def cantidad_nodos(self) -> int:
        return len(self._nodos)

    #devuelve la cantidad total de aristas del grafo
    def cantidad_aristas(self) -> int:
        return len(self._aristas)
