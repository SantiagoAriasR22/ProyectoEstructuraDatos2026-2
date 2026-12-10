#implementacion propia de tabla hash con encadenamiento separado usando ListaEnlazada y redimensionamiento automatico

from typing import Generic, TypeVar

from estructuras.lista_enlazada import ListaEnlazada

#tipos genericos para clave y valor de la tabla hash
K = TypeVar("K")
V = TypeVar("V")


#par clave-valor guardado dentro de cada cubeta de la tabla hash
class _EntradaHash(Generic[K, V]):

    def __init__(self, clave: K, valor: V) -> None:
        self.clave: K = clave
        self.valor: V = valor


#tabla hash propia para insertar, buscar y eliminar por identificador en tiempo constante promedio
class TablaHash(Generic[K, V]):

    #umbral maximo de ocupacion antes de agrandar la tabla para evitar colisiones largas
    FACTOR_CARGA_MAX = 0.75

    #crea el arreglo inicial de cubetas vacias, cada una representada con una ListaEnlazada propia
    def __init__(self, capacidad_inicial: int = 53) -> None:
        if capacidad_inicial <= 0:
            raise ValueError("La capacidad inicial debe ser mayor a 0.")
        self._capacidad: int = capacidad_inicial
        self._tamano: int = 0
        self._buckets: list[ListaEnlazada[_EntradaHash[K, V]]] = [
            ListaEnlazada() for _ in range(self._capacidad)
        ]

    #retorna la cantidad total de claves guardadas en la tabla
    def __len__(self) -> int:
        return self._tamano

    #calcula el indice de cubeta de una clave aplicando hash polinomial base 31 para textos o modulo para enteros
    def _indice(self, clave: K) -> int:
        if isinstance(clave, str):
            h = 0
            for ch in clave:
                h = (h * 31 + ord(ch)) % self._capacidad
            return h
        if isinstance(clave, int):
            return abs(clave) % self._capacidad
        return abs(hash(clave)) % self._capacidad

    #duplica la capacidad de cubetas y vuelve a insertar todas las entradas cuando el factor de carga supera 0.75
    def _redimensionar(self) -> None:
        buckets_anteriores = self._buckets
        #usa 2 por capacidad mas 1 para mantener un numero impar y repartir mejor las claves
        self._capacidad = self._capacidad * 2 + 1
        self._buckets = [ListaEnlazada() for _ in range(self._capacidad)]
        self._tamano = 0
        #recalcula la posicion de cada entrada previa con la nueva capacidad
        for bucket in buckets_anteriores:
            for entrada in bucket:
                self.insertar(entrada.clave, entrada.valor)

    #inserta una clave nueva o actualiza su valor si ya existia en su cubeta
    def insertar(self, clave: K, valor: V) -> None:
        #antes de insertar revisa si se supera el factor de carga maximo para redimensionar
        if (self._tamano + 1) / self._capacidad > self.FACTOR_CARGA_MAX:
            self._redimensionar()

        idx = self._indice(clave)
        bucket = self._buckets[idx]
        #si la clave ya esta en la lista enlazada de la cubeta, solo reemplaza su valor
        existente = bucket.buscar(lambda e: e.clave == clave)
        if existente is not None:
            existente.valor = valor
            return

        #si es clave nueva, la agrega al final de la cubeta y aumenta el contador
        bucket.agregar_al_final(_EntradaHash(clave, valor))
        self._tamano += 1

    #devuelve el valor asociado a la clave, o None si no existe en la tabla
    def obtener(self, clave: K) -> V | None:
        bucket = self._buckets[self._indice(clave)]
        entrada = bucket.buscar(lambda e: e.clave == clave)
        return entrada.valor if entrada is not None else None

    #retorna True si la clave esta registrada en la tabla
    def contiene(self, clave: K) -> bool:
        return self.obtener(clave) is not None

    #elimina la entrada asociada a la clave en su cubeta y retorna True si existia
    def eliminar(self, clave: K) -> bool:
        bucket = self._buckets[self._indice(clave)]
        eliminado = bucket.eliminar_primero_que(lambda e: e.clave == clave)
        if eliminado:
            self._tamano -= 1
        return eliminado

    #recorre todas las cubetas y devuelve una lista con todas las claves almacenadas
    def claves(self) -> list[K]:
        resultado: list[K] = []
        for bucket in self._buckets:
            for entrada in bucket:
                resultado.append(entrada.clave)
        return resultado

    #recorre todas las cubetas y devuelve una lista con todos los valores almacenados
    def valores(self) -> list[V]:
        resultado: list[V] = []
        for bucket in self._buckets:
            for entrada in bucket:
                resultado.append(entrada.valor)
        return resultado

    #recorre todas las cubetas y devuelve una lista de tuplas clave y valor
    def items(self) -> list[tuple[K, V]]:
        resultado: list[tuple[K, V]] = []
        for bucket in self._buckets:
            for entrada in bucket:
                resultado.append((entrada.clave, entrada.valor))
        return resultado

    #permite usar el operador in sobre la tabla hash, por ejemplo clave in tabla
    def __contains__(self, clave: K) -> bool:
        return self.contiene(clave)
