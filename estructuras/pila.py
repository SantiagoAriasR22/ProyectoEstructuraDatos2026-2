#implementacion propia de pila LIFO usada en el recorrido DFS y en la reconstruccion de caminos

from typing import Generic, TypeVar

#tipo generico para los elementos almacenados en la pila
T = TypeVar("T")


#nodo interno que guarda el dato y la referencia al nodo que queda debajo en la pila
class _NodoPila(Generic[T]):

    def __init__(self, dato: T, siguiente: "_NodoPila[T] | None" = None) -> None:
        self.dato: T = dato
        self.siguiente: _NodoPila[T] | None = siguiente


#pila LIFO implementada con nodos enlazados donde todas las operaciones son de tiempo constante
class Pila(Generic[T]):

    #inicia la pila vacia sin tope y con tamano cero
    def __init__(self) -> None:
        self._tope: _NodoPila[T] | None = None
        self._tamano: int = 0

    #permite consultar cuantos elementos tiene la pila usando len
    def __len__(self) -> int:
        return self._tamano

    #retorna True si no hay elementos en la pila
    def esta_vacia(self) -> bool:
        return self._tamano == 0

    #coloca un nuevo elemento encima del tope actual en tiempo constante
    def apilar(self, dato: T) -> None:
        self._tope = _NodoPila(dato, self._tope)
        self._tamano += 1

    #saca y devuelve el ultimo elemento que entro a la pila en tiempo constante
    def desapilar(self) -> T:
        if self._tope is None:
            raise IndexError("No se puede desapilar de una pila vacía.")
        dato = self._tope.dato
        #el nodo que estaba debajo pasa a ser el nuevo tope
        self._tope = self._tope.siguiente
        self._tamano -= 1
        return dato

    #consulta el elemento que esta en la cima sin sacarlo de la pila
    def cima(self) -> T:
        if self._tope is None:
            raise IndexError("La pila está vacía.")
        return self._tope.dato
