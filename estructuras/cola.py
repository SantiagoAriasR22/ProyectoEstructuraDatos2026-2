"""Implementación propia de Cola (FIFO) para BFS y procesamiento de eventos."""

from typing import Generic, TypeVar

T = TypeVar("T")


class _NodoCola(Generic[T]):
    """Nodo interno para la cola enlazada."""

    def __init__(self, dato: T) -> None:
        self.dato: T = dato
        self.siguiente: _NodoCola[T] | None = None


class Cola(Generic[T]):
    """Cola FIFO implementada con nodos enlazados (todas las operaciones en O(1))."""

    def __init__(self) -> None:
        self._frente: _NodoCola[T] | None = None
        self._final: _NodoCola[T] | None = None
        self._tamano: int = 0

    def __len__(self) -> int:
        return self._tamano

    def esta_vacia(self) -> bool:
        return self._tamano == 0

    def encolar(self, dato: T) -> None:
        """Agrega un elemento al final de la cola en O(1)."""
        nuevo = _NodoCola(dato)
        if self._final is None:
            self._frente = nuevo
            self._final = nuevo
        else:
            self._final.siguiente = nuevo
            self._final = nuevo
        self._tamano += 1

    def desencolar(self) -> T:
        """Extrae y retorna el elemento al frente de la cola en O(1)."""
        if self._frente is None:
            raise IndexError("No se puede desencolar de una cola vacía.")
        dato = self._frente.dato
        self._frente = self._frente.siguiente
        if self._frente is None:
            self._final = None
        self._tamano -= 1
        return dato

    def frente(self) -> T:
        """Consulta el elemento al frente sin extraerlo en O(1)."""
        if self._frente is None:
            raise IndexError("La cola está vacía.")
        return self._frente.dato
