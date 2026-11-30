"""Implementación propia de Pila (LIFO) para DFS y reconstrucción de caminos."""

from typing import Generic, TypeVar

T = TypeVar("T")


class _NodoPila(Generic[T]):
    """Nodo interno para la pila enlazada."""

    def __init__(self, dato: T, siguiente: "_NodoPila[T] | None" = None) -> None:
        self.dato: T = dato
        self.siguiente: _NodoPila[T] | None = siguiente


class Pila(Generic[T]):
    """Pila LIFO implementada con nodos enlazados (todas las operaciones en O(1))."""

    def __init__(self) -> None:
        self._tope: _NodoPila[T] | None = None
        self._tamano: int = 0

    def __len__(self) -> int:
        return self._tamano

    def esta_vacia(self) -> bool:
        return self._tamano == 0

    def apilar(self, dato: T) -> None:
        """Inserta un elemento en la cima de la pila en O(1)."""
        self._tope = _NodoPila(dato, self._tope)
        self._tamano += 1

    def desapilar(self) -> T:
        """Extrae y retorna el elemento de la cima en O(1)."""
        if self._tope is None:
            raise IndexError("No se puede desapilar de una pila vacía.")
        dato = self._tope.dato
        self._tope = self._tope.siguiente
        self._tamano -= 1
        return dato

    def cima(self) -> T:
        """Consulta el elemento en la cima sin extraerlo en O(1)."""
        if self._tope is None:
            raise IndexError("La pila está vacía.")
        return self._tope.dato
