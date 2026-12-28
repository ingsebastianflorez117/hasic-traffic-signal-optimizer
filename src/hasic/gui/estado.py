"""Documento abierto, historial de cambios y resultado vigente."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from ..core.modelo import Interseccion, interseccion_nueva

MAX_HISTORIA = 100


class Estado(QObject):
    cambiado = Signal()  # cambió la intersección: hay que redibujar y recalcular
    reemplazado = Signal()  # se abrió otro documento, o se deshizo: recargar formularios
    seleccion = Signal(str)  # acceso seleccionado

    def __init__(self):
        super().__init__()
        self.ruta: str | None = None
        self._cargar(interseccion_nueva())

    def _cargar(self, inter: Interseccion) -> None:
        self.inter = inter
        self.acceso = next(iter(inter.accesos), "")
        self._historia = [inter.a_dict()]
        self._pos = 0
        self._guardado = self._historia[0]

    def abrir(self, inter: Interseccion, ruta: str | None) -> None:
        self.ruta = ruta
        self._cargar(inter)
        self.reemplazado.emit()

    @property
    def sucio(self) -> bool:
        return self._historia[self._pos] != self._guardado

    def marcar_guardado(self, ruta: str) -> None:
        self.ruta, self._guardado = ruta, self._historia[self._pos]

    def confirmar(self) -> None:
        """Registra el estado actual como un paso que se puede deshacer."""
        actual = self.inter.a_dict()
        if actual == self._historia[self._pos]:
            return
        self._historia = [*self._historia[: self._pos + 1], actual][-MAX_HISTORIA:]
        self._pos = len(self._historia) - 1
        self.cambiado.emit()

    def mover_historia(self, paso: int) -> None:
        nueva = self._pos + paso
        if 0 <= nueva < len(self._historia):
            self._pos = nueva
            self.inter = Interseccion.de_dict(self._historia[nueva])
            if self.acceso not in self.inter.accesos:
                self.acceso = next(iter(self.inter.accesos), "")
            self.reemplazado.emit()

    def seleccionar(self, acceso: str) -> None:
        if acceso in self.inter.accesos and acceso != self.acceso:
            self.acceso = acceso
            self.seleccion.emit(acceso)
