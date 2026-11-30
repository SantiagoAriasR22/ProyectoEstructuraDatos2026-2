"""Implementación propia de Grafo Dirigido con Lista de Adyacencia y Tabla Hash."""

from typing import Any

from estructuras.lista_enlazada import ListaEnlazada
from estructuras.tabla_hash import TablaHash


class _ConexionArista:
    """Representa una arista dirigida almacenada en las listas de adyacencia."""

    def __init__(self, arista_id: str, origen: str, destino: str, datos: Any) -> None:
        self.id: str = arista_id
        self.origen: str = origen
        self.destino: str = destino
        self.datos: Any = datos


class GrafoDirigido:
    """Grafo dirigido propio para la red de alcantarillado de Ciudad Bicentenario.

    Usa exclusivamente estructuras propias:
    - TablaHash para acceso O(1) a nodos y aristas (tuberías) por identificador.
    - ListaEnlazada para las listas de adyacencia saliente y entrante de cada nodo.
    """

    def __init__(self) -> None:
        self._nodos: TablaHash[str, Any] = TablaHash()
        self._adyacencia_saliente: TablaHash[str, ListaEnlazada[_ConexionArista]] = TablaHash()
        self._adyacencia_entrante: TablaHash[str, ListaEnlazada[_ConexionArista]] = TablaHash()
        self._aristas: TablaHash[str, _ConexionArista] = TablaHash()

    def agregar_nodo(self, nodo_id: str, datos: Any = None) -> None:
        """Registra un nuevo vértice en el grafo. Rechaza identificadores duplicados."""
        if not nodo_id:
            raise ValueError("El identificador del nodo no puede estar vacío.")
        if self._nodos.contiene(nodo_id):
            raise ValueError(f"Ya existe un nodo con identificador '{nodo_id}'.")

        self._nodos.insertar(nodo_id, datos)
        self._adyacencia_saliente.insertar(nodo_id, ListaEnlazada())
        self._adyacencia_entrante.insertar(nodo_id, ListaEnlazada())

    def agregar_arista(
        self,
        arista_id: str,
        origen: str,
        destino: str,
        datos: Any = None,
    ) -> None:
        """Agrega una arista dirigida (tubería) desde origen hacia destino."""
        if not arista_id:
            raise ValueError("El identificador de la arista no puede estar vacío.")
        if self._aristas.contiene(arista_id):
            raise ValueError(f"Ya existe una arista con identificador '{arista_id}'.")
        if not self._nodos.contiene(origen):
            raise KeyError(f"El nodo origen '{origen}' no existe en el grafo.")
        if not self._nodos.contiene(destino):
            raise KeyError(f"El nodo destino '{destino}' no existe en el grafo.")

        conexion = _ConexionArista(arista_id, origen, destino, datos)
        self._aristas.insertar(arista_id, conexion)

        lista_saliente = self._adyacencia_saliente.obtener(origen)
        lista_entrante = self._adyacencia_entrante.obtener(destino)
        assert lista_saliente is not None and lista_entrante is not None
        lista_saliente.agregar_al_final(conexion)
        lista_entrante.agregar_al_final(conexion)

    def contiene_nodo(self, nodo_id: str) -> bool:
        return self._nodos.contiene(nodo_id)

    def contiene_arista(self, arista_id: str) -> bool:
        return self._aristas.contiene(arista_id)

    def obtener_nodo(self, nodo_id: str) -> Any | None:
        """Consulta un nodo (alcantarilla o pozo) por su ID en O(1)."""
        return self._nodos.obtener(nodo_id)

    def obtener_arista(self, arista_id: str) -> Any | None:
        """Consulta los datos de una tubería por su ID en O(1)."""
        conexion = self._aristas.obtener(arista_id)
        return conexion.datos if conexion is not None else None

    def obtener_aristas_salientes(self, nodo_id: str) -> list[Any]:
        """Retorna las tuberías que salen del nodo dado."""
        lista = self._adyacencia_saliente.obtener(nodo_id)
        if lista is None:
            raise KeyError(f"El nodo '{nodo_id}' no existe en el grafo.")
        return [conexion.datos for conexion in lista]

    def obtener_aristas_entrantes(self, nodo_id: str) -> list[Any]:
        """Retorna las tuberías que llegan al nodo dado (útil para convergencias)."""
        lista = self._adyacencia_entrante.obtener(nodo_id)
        if lista is None:
            raise KeyError(f"El nodo '{nodo_id}' no existe en el grafo.")
        return [conexion.datos for conexion in lista]

    def obtener_vecinos(self, nodo_id: str) -> list[str]:
        """Retorna los IDs de los nodos destino alcanzables directamente desde nodo_id."""
        lista = self._adyacencia_saliente.obtener(nodo_id)
        if lista is None:
            raise KeyError(f"El nodo '{nodo_id}' no existe en el grafo.")
        return [conexion.destino for conexion in lista]

    def obtener_todos_los_nodos(self) -> list[str]:
        return self._nodos.claves()

    def obtener_todas_las_aristas(self) -> list[Any]:
        return [conexion.datos for conexion in self._aristas.valores()]

    def cantidad_nodos(self) -> int:
        return len(self._nodos)

    def cantidad_aristas(self) -> int:
        return len(self._aristas)
