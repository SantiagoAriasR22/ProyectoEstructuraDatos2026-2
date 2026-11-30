"""Implementación propia de Tabla Hash con encadenamiento separado y rehashing."""

from typing import Generic, TypeVar

from estructuras.lista_enlazada import ListaEnlazada

K = TypeVar("K")
V = TypeVar("V")


class _EntradaHash(Generic[K, V]):
    """Par clave-valor almacenado dentro de un bucket de la tabla hash."""

    def __init__(self, clave: K, valor: V) -> None:
        self.clave: K = clave
        self.valor: V = valor


class TablaHash(Generic[K, V]):
    """Tabla hash propia para consultas O(1) promedio por identificador."""

    FACTOR_CARGA_MAX = 0.75

    def __init__(self, capacidad_inicial: int = 53) -> None:
        if capacidad_inicial <= 0:
            raise ValueError("La capacidad inicial debe ser mayor a 0.")
        self._capacidad: int = capacidad_inicial
        self._tamano: int = 0
        self._buckets: list[ListaEnlazada[_EntradaHash[K, V]]] = [
            ListaEnlazada() for _ in range(self._capacidad)
        ]

    def __len__(self) -> int:
        return self._tamano

    def _indice(self, clave: K) -> int:
        """Función hash polinomial (estilo Java String.hashCode) sobre la clave."""
        if isinstance(clave, str):
            h = 0
            for ch in clave:
                h = (h * 31 + ord(ch)) % self._capacidad
            return h
        if isinstance(clave, int):
            return abs(clave) % self._capacidad
        return abs(hash(clave)) % self._capacidad

    def _redimensionar(self) -> None:
        """Duplica la capacidad y reubica las entradas cuando el factor de carga supera 0.75."""
        buckets_anteriores = self._buckets
        self._capacidad = self._capacidad * 2 + 1
        self._buckets = [ListaEnlazada() for _ in range(self._capacidad)]
        self._tamano = 0
        for bucket in buckets_anteriores:
            for entrada in bucket:
                self.insertar(entrada.clave, entrada.valor)

    def insertar(self, clave: K, valor: V) -> None:
        """Inserta o actualiza el valor asociado a la clave."""
        if (self._tamano + 1) / self._capacidad > self.FACTOR_CARGA_MAX:
            self._redimensionar()

        idx = self._indice(clave)
        bucket = self._buckets[idx]
        existente = bucket.buscar(lambda e: e.clave == clave)
        if existente is not None:
            existente.valor = valor
            return

        bucket.agregar_al_final(_EntradaHash(clave, valor))
        self._tamano += 1

    def obtener(self, clave: K) -> V | None:
        """Devuelve el valor asociado a la clave, o None si no existe."""
        bucket = self._buckets[self._indice(clave)]
        entrada = bucket.buscar(lambda e: e.clave == clave)
        return entrada.valor if entrada is not None else None

    def contiene(self, clave: K) -> bool:
        """Retorna True si la clave existe en la tabla."""
        return self.obtener(clave) is not None

    def eliminar(self, clave: K) -> bool:
        """Elimina la entrada asociada a la clave. Retorna True si existía."""
        bucket = self._buckets[self._indice(clave)]
        eliminado = bucket.eliminar_primero_que(lambda e: e.clave == clave)
        if eliminado:
            self._tamano -= 1
        return eliminado

    def claves(self) -> list[K]:
        """Retorna todas las claves almacenadas."""
        resultado: list[K] = []
        for bucket in self._buckets:
            for entrada in bucket:
                resultado.append(entrada.clave)
        return resultado

    def valores(self) -> list[V]:
        """Retorna todos los valores almacenados."""
        resultado: list[V] = []
        for bucket in self._buckets:
            for entrada in bucket:
                resultado.append(entrada.valor)
        return resultado

    def items(self) -> list[tuple[K, V]]:
        """Retorna todos los pares (clave, valor)."""
        resultado: list[tuple[K, V]] = []
        for bucket in self._buckets:
            for entrada in bucket:
                resultado.append((entrada.clave, entrada.valor))
        return resultado

    def __contains__(self, clave: K) -> bool:
        return self.contiene(clave)
