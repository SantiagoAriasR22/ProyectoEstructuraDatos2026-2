#implementacion propia de lista simplemente enlazada usada en adyacencias, tabla hash e historial de simulacion

from typing import Callable, Generic, Iterator, TypeVar

#tipo generico para que la lista pueda guardar cualquier clase de objeto
T = TypeVar("T")


#nodo individual que guarda un dato y el enlace al siguiente nodo de la lista
class NodoLista(Generic[T]):

    def __init__(self, dato: T) -> None:
        self.dato: T = dato
        self.siguiente: NodoLista[T] | None = None


#lista simplemente enlazada con punteros a cabeza y cola para inserciones rapidas en ambos extremos
class ListaEnlazada(Generic[T]):

    #inicia la lista vacia sin nodos y con tamano cero
    def __init__(self) -> None:
        self.cabeza: NodoLista[T] | None = None
        self.cola: NodoLista[T] | None = None
        self._tamano: int = 0

    #permite consultar la cantidad de elementos con len en tiempo constante
    def __len__(self) -> int:
        return self._tamano

    #retorna True cuando la lista no tiene ningun nodo
    def esta_vacia(self) -> bool:
        return self._tamano == 0

    #inserta un nuevo nodo al principio de la lista en tiempo constante
    def agregar_al_inicio(self, dato: T) -> None:
        nuevo = NodoLista(dato)
        #si la lista estaba vacia, cabeza y cola apuntan al mismo nodo nuevo
        if self.cabeza is None:
            self.cabeza = nuevo
            self.cola = nuevo
        else:
            #el nuevo nodo apunta a la antigua cabeza y pasa a ser el primero
            nuevo.siguiente = self.cabeza
            self.cabeza = nuevo
        self._tamano += 1

    #inserta un nuevo nodo al final en tiempo constante gracias al puntero cola
    def agregar_al_final(self, dato: T) -> None:
        nuevo = NodoLista(dato)
        #si la lista estaba vacia, cabeza y cola apuntan al mismo nodo nuevo
        if self.cola is None:
            self.cabeza = nuevo
            self.cola = nuevo
        else:
            #engancha el nodo nuevo despues de la antigua cola y actualiza cola
            self.cola.siguiente = nuevo
            self.cola = nuevo
        self._tamano += 1

    #recorre la lista desde cabeza hasta llegar a la posicion pedida en tiempo lineal
    def obtener(self, indice: int) -> T:
        if indice < 0 or indice >= self._tamano:
            raise IndexError(f"Índice fuera de rango: {indice}")
        actual = self.cabeza
        for _ in range(indice):
            assert actual is not None
            actual = actual.siguiente
        assert actual is not None
        return actual.dato

    #devuelve directamente el dato del ultimo nodo en tiempo constante usando el puntero cola
    def obtener_ultimo(self) -> T:
        if self.cola is None:
            raise IndexError("La lista enlazada está vacía.")
        return self.cola.dato

    #recorre nodo por nodo y retorna el primer elemento que cumpla la funcion predicado, o None si no existe
    def buscar(self, predicado: Callable[[T], bool]) -> T | None:
        actual = self.cabeza
        while actual is not None:
            if predicado(actual.dato):
                return actual.dato
            actual = actual.siguiente
        return None

    #busca y desconecta el primer nodo que cumpla el predicado, ajustando cabeza y cola si hace falta
    def eliminar_primero_que(self, predicado: Callable[[T], bool]) -> bool:
        anterior: NodoLista[T] | None = None
        actual = self.cabeza
        while actual is not None:
            if predicado(actual.dato):
                #si el nodo a borrar era el primero, mueve cabeza al siguiente
                if anterior is None:
                    self.cabeza = actual.siguiente
                else:
                    #salta el nodo borrado conectando el anterior con el siguiente
                    anterior.siguiente = actual.siguiente
                #si el nodo borrado era el ultimo, actualiza el puntero cola
                if actual is self.cola:
                    self.cola = anterior
                self._tamano -= 1
                return True
            anterior = actual
            actual = actual.siguiente
        return False

    #convierte todos los elementos de la lista enlazada a una lista normal de Python
    def a_lista(self) -> list[T]:
        return [dato for dato in self]

    #permite recorrer la lista enlazada con un ciclo for desde cabeza hasta cola
    def __iter__(self) -> Iterator[T]:
        actual = self.cabeza
        while actual is not None:
            yield actual.dato
            actual = actual.siguiente
