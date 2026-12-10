#implementacion propia de cola FIFO usada en BFS y en el transito de agua dentro de cada tuberia

from typing import Generic, Iterator, TypeVar

#tipo generico para los elementos que viajan en la cola
T = TypeVar("T")


#nodo interno de la cola que guarda un dato y el enlace hacia el siguiente en fila
class _NodoCola(Generic[T]):

    def __init__(self, dato: T) -> None:
        self.dato: T = dato
        self.siguiente: _NodoCola[T] | None = None


#cola FIFO enlazada con punteros a frente y final para encolar y desencolar en tiempo constante
class Cola(Generic[T]):

    #inicia la cola vacia sin frente, sin final y con tamano cero
    def __init__(self) -> None:
        self._frente: _NodoCola[T] | None = None
        self._final: _NodoCola[T] | None = None
        self._tamano: int = 0

    #permite consultar cuantos elementos tiene la cola con len
    def __len__(self) -> int:
        return self._tamano

    #retorna True si la cola no contiene elementos
    def esta_vacia(self) -> bool:
        return self._tamano == 0

    #agrega un elemento al final de la fila en tiempo constante
    def encolar(self, dato: T) -> None:
        nuevo = _NodoCola(dato)
        #si estaba vacia, frente y final apuntan al mismo nodo
        if self._final is None:
            self._frente = nuevo
            self._final = nuevo
        else:
            #engancha el nodo nuevo detras del ultimo y mueve el puntero final
            self._final.siguiente = nuevo
            self._final = nuevo
        self._tamano += 1

    #extrae y devuelve el primer elemento que entro a la cola en tiempo constante
    def desencolar(self) -> T:
        if self._frente is None:
            raise IndexError("No se puede desencolar de una cola vacía.")
        dato = self._frente.dato
        #avanza el frente al siguiente nodo de la fila
        self._frente = self._frente.siguiente
        #si al sacar ese elemento la cola quedo vacia, tambien limpia el puntero final
        if self._frente is None:
            self._final = None
        self._tamano -= 1
        return dato

    #consulta el elemento que esta al frente sin quitarlo de la cola
    def frente(self) -> T:
        if self._frente is None:
            raise IndexError("La cola está vacía.")
        return self._frente.dato

    #recorre todos los elementos del frente al final sin modificar ni vaciar la cola
    def __iter__(self) -> Iterator[T]:
        actual = self._frente
        while actual is not None:
            yield actual.dato
            actual = actual.siguiente

    #devuelve una lista de solo lectura con los elementos del frente al final, usada por el simulador para animar el flujo
    def como_lista(self) -> list[T]:
        return [dato for dato in self]
