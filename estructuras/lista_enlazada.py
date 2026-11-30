"""Implementación propia de Lista Enlazada (adyacencia, encadenamiento e historial)."""

from typing import Callable, Generic, Iterator, TypeVar

T = TypeVar("T")


class NodoLista(Generic[T]):
    """Nodo simple para la lista enlazada."""

    def __init__(self, dato: T) -> None:
        self.dato: T = dato
        self.siguiente: NodoLista[T] | None = None


class ListaEnlazada(Generic[T]):
    """Lista simplemente enlazada implementada desde cero."""

    def __init__(self) -> None:
        self.cabeza: NodoLista[T] | None = None
        self.cola: NodoLista[T] | None = None
        self._tamano: int = 0

    def __len__(self) -> int:
        return self._tamano

    def esta_vacia(self) -> bool:
        return self._tamano == 0

    def agregar_al_inicio(self, dato: T) -> None:
        """Inserta un elemento al inicio en O(1)."""
        nuevo = NodoLista(dato)
        if self.cabeza is None:
            self.cabeza = nuevo
            self.cola = nuevo
        else:
            nuevo.siguiente = self.cabeza
            self.cabeza = nuevo
        self._tamano += 1

    def agregar_al_final(self, dato: T) -> None:
        """Inserta un elemento al final en O(1) usando puntero a cola."""
        nuevo = NodoLista(dato)
        if self.cola is None:
            self.cabeza = nuevo
            self.cola = nuevo
        else:
            self.cola.siguiente = nuevo
            self.cola = nuevo
        self._tamano += 1

    def obtener(self, indice: int) -> T:
        """Devuelve el elemento en la posición dada en O(n)."""
        if indice < 0 or indice >= self._tamano:
            raise IndexError(f"Índice fuera de rango: {indice}")
        actual = self.cabeza
        for _ in range(indice):
            assert actual is not None
            actual = actual.siguiente
        assert actual is not None
        return actual.dato

    def obtener_ultimo(self) -> T:
        """Devuelve el último elemento en O(1)."""
        if self.cola is None:
            raise IndexError("La lista enlazada está vacía.")
        return self.cola.dato

    def buscar(self, predicado: Callable[[T], bool]) -> T | None:
        """Retorna el primer elemento que cumpla el predicado, o None."""
        actual = self.cabeza
        while actual is not None:
            if predicado(actual.dato):
                return actual.dato
            actual = actual.siguiente
        return None

    def eliminar_primero_que(self, predicado: Callable[[T], bool]) -> bool:
        """Elimina el primer elemento que cumpla el predicado. Retorna True si eliminó."""
        anterior: NodoLista[T] | None = None
        actual = self.cabeza
        while actual is not None:
            if predicado(actual.dato):
                if anterior is None:
                    self.cabeza = actual.siguiente
                else:
                    anterior.siguiente = actual.siguiente
                if actual is self.cola:
                    self.cola = anterior
                self._tamano -= 1
                return True
            anterior = actual
            actual = actual.siguiente
        return False

    def a_lista(self) -> list[T]:
        """Convierte los elementos a una lista de Python (útil para reportes/UI)."""
        return [dato for dato in self]

    def __iter__(self) -> Iterator[T]:
        actual = self.cabeza
        while actual is not None:
            yield actual.dato
            actual = actual.siguiente
