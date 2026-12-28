"""Dibujo interactivo de la intersección.

Todo el dibujo se rehace a partir de la Geometria en cada cambio. Los controladores
(cuadros azules) del acceso seleccionado modifican el modelo al arrastrarlos.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsScene,
    QGraphicsView,
    QInputDialog,
    QMenu,
    QToolTip,
)

from ..core.codificacion import ACCESOS, NOMBRE_ACCESO
from ..core.conflictos import puntos_de_conflicto
from ..core.geometria import LARGO_TRAMO, Geometria
from ..core.modelo import ErrorDeDatos, Isla
from ..utils import graficos as gr
from . import edicion
from .estado import Estado

AZUL = "#2a78d6"
RADIO_CONTROL = 9  # píxeles


@dataclass
class Control:
    tipo: str
    x: float
    y: float
    indice: int = 0
    ayuda: str = ""


def _redondear(v: float, paso: float, minimo: float, maximo: float) -> float:
    return round(min(maximo, max(minimo, round(v / paso) * paso)), 3)


class Lienzo(QGraphicsView):
    editado = Signal()  # durante un arrastre, para refrescar los formularios

    def __init__(self, estado: Estado):
        super().__init__()
        self.estado = estado
        self.ver_conflictos = False
        self._arrastre: Control | None = None
        self._isla: tuple[int, float, float] | None = None
        self._paneo = None
        self._ajustado = False
        self.controles: list[Control] = []
        self.geo: Geometria | None = None
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setBackgroundBrush(QColor(gr.ANDEN))
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setMinimumSize(360, 300)
        estado.cambiado.connect(self.redibujar)
        estado.reemplazado.connect(self.redibujar)
        estado.seleccion.connect(lambda _: self.redibujar())
        self.redibujar()

    # --- dibujo -------------------------------------------------------------------
    def redibujar(self) -> None:
        self.scene().clear()
        self.controles = []
        inter = self.estado.inter
        self.geo = geo = Geometria(inter)
        self._poligono(geo.contorno(), gr.CALZADA, gr.TINTA)
        for a, g in geo.accesos.items():
            self._acceso(a, g)
        for i, isla in enumerate(inter.islas):
            self._poligono(gr.puntos_isla(isla), gr.SEPARADOR, gr.TINTA)
            self.controles.append(Control("isla", isla.x, isla.y, i, "Arrastre para mover la isla"))
        if self.ver_conflictos:
            for t in geo.trayectorias:
                self._linea(t.puntos, "#ffffff", 0.12)
            for p in puntos_de_conflicto(geo):
                self._circulo(p.x, p.y, 0.45, gr.COLOR_PUNTO[p.tipo], "#ffffff")
        if self.estado.acceso in geo.accesos:
            self._controles(self.estado.acceso)
        r = max(g.detencion for g in geo.accesos.values()) + LARGO_TRAMO - 5
        self.setSceneRect(-r * 1.5, -r * 1.5, 3 * r, 3 * r)
        if not self._ajustado:
            self.ajustar_vista()

    def _acceso(self, a: str, g) -> None:
        acc = self.estado.inter.accesos[a]
        lejos = g.detencion + LARGO_TRAMO
        if g.carriles and g.salidas:
            if acc.separador > 0:
                for t0, t1 in gr.tramos_separador(g, acc):
                    m = acc.separador / 2
                    self._poligono(gr.esquinas_rectangulo(g, t0, t1, -m, m), gr.SEPARADOR, gr.TINTA)
            else:
                self._linea([g.punto(g.detencion, 0), g.punto(lejos, 0)], gr.AMARILLO, 0.15)
        for lista in (g.carriles, g.salidas):
            for (d1, w1), (d2, _) in zip(lista, lista[1:]):
                b = d1 + math.copysign(w1 / 2, d2 - d1)
                self._linea([g.punto(g.detencion, b), g.punto(lejos, b)], "#ffffff", 0.12, True)
        if g.carriles:
            ini = g.carriles[0][0] - g.carriles[0][1] / 2
            self._poligono(
                gr.esquinas_rectangulo(
                    g, g.detencion, g.detencion + acc.ancho_linea_detencion, ini, g.borde_entrada
                ), "#ffffff",
            )
            for (desvio, _), carril in zip(g.carriles, acc.carriles):
                for linea in gr.flechas_carril(g, desvio, carril.giros, g.detencion + 3):
                    self._flecha(linea)
        for (desvio, _) in g.salidas:
            self._flecha(np.array([g.punto(g.detencion + 14, desvio), g.punto(g.detencion + 18, desvio)]))
        if g.cebra_ini is not None:
            for f in gr.franjas_cebra(g):
                self._poligono(f, "#ffffff")
            largo = acc.cebra.longitud or g.longitud_cebra
            self._texto(
                g.punto((g.cebra_ini + g.cebra_fin) / 2, g.lado_cebra[1] + 5),
                f"{acc.cebra.ancho:.1f} × {largo:.1f} m", 1.5,
            )
        for p in gr.posiciones_semaforos(self.geo, a):
            self._circulo(*p, 0.8, gr.TINTA, "#ffffff")
            self._circulo(*p, 0.4, gr.VERDE)
        elegido = a == self.estado.acceso
        self._texto(
            g.punto(g.detencion + 24, g.borde_entrada + 5), NOMBRE_ACCESO[a], 2.6, True,
            AZUL if elegido else gr.TINTA,
        )

    def _controles(self, a: str) -> None:
        g, acc = self.geo.accesos[a], self.estado.inter.accesos[a]

        def poner(tipo, p, ayuda, i=0):
            self.controles.append(Control(tipo, float(p[0]), float(p[1]), i, ayuda))

        poner("rumbo", g.punto(g.detencion + 33, 0), f"Rumbo: {acc.rumbo:.0f}°")
        t = g.detencion + 9
        for i, (desvio, ancho) in enumerate(g.carriles):
            poner("carril", g.punto(t, desvio + ancho / 2), f"Carril {i + 1}: {ancho:.2f} m", i)
        if g.salidas:
            poner("salida", g.punto(t, g.borde_salida),
                  f"Carriles de salida: {acc.ancho_carril_salida:.2f} m")
        if g.carriles and g.salidas:
            poner("separador", g.punto(t + 9, acc.separador / 2), f"Separador: {acc.separador:.2f} m")
        lado = g.borde_salida if g.salidas else g.lado_cebra[0]
        if g.cebra_ini is not None:
            poner("retranqueo", g.punto(g.cebra_ini, lado / 2),
                  f"Retranqueo de la cebra: {acc.cebra.retranqueo:.2f} m")
            poner("cebra", g.punto(g.cebra_fin, lado / 2), f"Ancho de cebra: {acc.cebra.ancho:.2f} m")
        if g.carriles:
            poner("detencion", g.punto(g.detencion, (g.carriles[0][0] + g.borde_entrada) / 2),
                  f"Línea de detención a {acc.distancia_detencion:.2f} m")
        for c in self.controles:
            if c.tipo != "isla":
                forma = self._circulo if c.tipo == "rumbo" else self._cuadro
                forma(c.x, c.y, 0.65, AZUL, "#ffffff")

    # --- primitivas (la escena tiene el eje y hacia abajo) ---------------------------
    @staticmethod
    def _qp(p) -> QPointF:
        return QPointF(float(p[0]), -float(p[1]))

    def _poligono(self, pts, relleno, borde=None):
        pluma = QPen(QColor(borde), 0.12) if borde else QPen(Qt.PenStyle.NoPen)
        self.scene().addPolygon(QPolygonF([self._qp(p) for p in pts]), pluma, QBrush(QColor(relleno)))

    def _linea(self, pts, color, ancho, discontinua=False):
        pluma = QPen(QColor(color), ancho)
        if discontinua:
            pluma.setDashPattern([14, 12])
        qp = [self._qp(p) for p in pts]
        for p, q in zip(qp, qp[1:]):
            self.scene().addLine(p.x(), p.y(), q.x(), q.y(), pluma)

    def _flecha(self, linea):
        self._linea(linea, "#ffffff", 0.22)
        d = linea[-1] - linea[-2]
        d = d / np.linalg.norm(d)
        n = np.array([-d[1], d[0]])
        self._poligono([linea[-1] + d * 0.7, linea[-1] + n * 0.4, linea[-1] - n * 0.4], "#ffffff")

    def _circulo(self, x, y, r, relleno, borde=None):
        pluma = QPen(QColor(borde), 0.15) if borde else QPen(Qt.PenStyle.NoPen)
        self.scene().addEllipse(x - r, -y - r, 2 * r, 2 * r, pluma, QBrush(QColor(relleno)))

    def _cuadro(self, x, y, r, relleno, borde):
        self.scene().addRect(
            x - r, -y - r, 2 * r, 2 * r, QPen(QColor(borde), 0.15), QBrush(QColor(relleno))
        )

    def _texto(self, p, s, alto, negrita=False, color=gr.TINTA):
        fuente = QFont()
        fuente.setPixelSize(20)
        fuente.setBold(negrita)
        t = self.scene().addSimpleText(s, fuente)
        t.setBrush(QColor(color))
        t.setScale(alto / 20)
        b = t.boundingRect()
        q = self._qp(p)
        t.setPos(q.x() - b.width() * alto / 40, q.y() - b.height() * alto / 40)

    # --- vista -----------------------------------------------------------------------
    def ajustar_vista(self) -> None:
        r = max(g.detencion for g in self.geo.accesos.values()) + 36
        self.fitInView(-r, -r, 2 * r, 2 * r, Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not self._ajustado:
            self.ajustar_vista()

    def wheelEvent(self, e):
        self._ajustado = True
        f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        if 1.5 < self.transform().m11() * f < 80:
            self.scale(f, f)

    # --- ratón -------------------------------------------------------------------------
    def _mundo(self, pos) -> np.ndarray:
        q = self.mapToScene(pos)
        return np.array([q.x(), -q.y()])

    def _control_en(self, pos) -> Control | None:
        def dist(c):
            q = self.mapFromScene(self._qp((c.x, c.y)))
            return math.hypot(q.x() - pos.x(), q.y() - pos.y())

        cercanos = [c for c in self.controles if dist(c) <= RADIO_CONTROL]
        return min(cercanos, key=dist, default=None)

    def acceso_en(self, p) -> tuple[str, int | None] | None:
        """Acceso bajo el punto y, si aplica, el índice del carril de entrada."""
        for a, g in self.geo.accesos.items():
            t, d = float(p @ g.u), float(p @ g.r)
            if t > g.esquina and g.borde_salida - 1 <= d <= g.borde_entrada + 1:
                for i, (desvio, ancho) in enumerate(g.carriles):
                    if abs(d - desvio) <= ancho / 2:
                        return a, i
                return a, None
        return None

    def mousePressEvent(self, e):
        pos = e.position().toPoint()
        if e.button() == Qt.MouseButton.LeftButton:
            c = self._control_en(pos)
            if c:
                self._arrastre = c
                return
            donde = self.acceso_en(self._mundo(pos))
            if donde:
                self.estado.seleccionar(donde[0])
                return
        if e.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._paneo = pos
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self._arrastre:
            self.mover_control(self._arrastre, self._mundo(pos))
            self.redibujar()
            self.editado.emit()
            c = next(
                (c for c in self.controles
                 if (c.tipo, c.indice) == (self._arrastre.tipo, self._arrastre.indice)), None)
            if c:
                QToolTip.showText(e.globalPosition().toPoint(), c.ayuda, self)
            return
        if self._paneo is not None:
            self._ajustado = True
            d = pos - self._paneo
            self._paneo = pos
            h, v = self.horizontalScrollBar(), self.verticalScrollBar()
            h.setValue(h.value() - d.x())
            v.setValue(v.value() - d.y())
            return
        c = self._control_en(pos)
        self.setCursor(Qt.CursorShape.SizeAllCursor if c else Qt.CursorShape.ArrowCursor)
        self.setToolTip(c.ayuda if c else "")

    def mouseReleaseEvent(self, e):
        self._paneo = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        if self._arrastre:
            self._arrastre = None
            self.estado.confirmar()

    def mover_control(self, c: Control, p: np.ndarray) -> None:
        """Lleva al modelo la posición a la que se arrastró un controlador."""
        inter = self.estado.inter
        if c.tipo == "isla":
            isla = inter.islas[c.indice]
            isla.x, isla.y = _redondear(p[0], 0.25, -80, 80), _redondear(p[1], 0.25, -80, 80)
            return
        a = self.estado.acceso
        acc, g = inter.accesos[a], self.geo.accesos[a]
        t, d = float(p @ g.u), float(p @ g.r)
        if c.tipo == "rumbo":
            nuevo = round(math.degrees(math.atan2(p[0], p[1])) / 5) * 5 % 360
            if self._rumbo_valido(a, nuevo):
                acc.rumbo = float(nuevo)
        elif c.tipo == "carril":
            desvio, ancho = g.carriles[c.indice]
            factor = 1 if g.salidas else 2  # calzada centrada: crece a ambos lados
            borde = desvio + ancho / 2
            acc.carriles[c.indice].ancho = _redondear(ancho + (d - borde) * factor, 0.05, 2.0, 7.0)
        elif c.tipo == "salida":
            media = acc.separador / 2 if g.carriles else 0
            total = (-d - media) * (1 if g.carriles else 2)
            acc.ancho_carril_salida = _redondear(total / acc.carriles_salida, 0.05, 2.0, 7.0)
        elif c.tipo == "separador":
            acc.separador = _redondear(2 * d, 0.1, 0.0, 30.0)
        elif c.tipo == "retranqueo":
            acc.cebra.retranqueo = _redondear(t - g.esquina, 0.1, 0.0, 15.0)
        elif c.tipo == "cebra":
            acc.cebra.ancho = _redondear(t - g.cebra_ini, 0.1, 1.0, 12.0)
        elif c.tipo == "detencion":
            base = g.cebra_fin if g.cebra_fin is not None else g.esquina
            acc.distancia_detencion = _redondear(t - base, 0.1, 0.0, 15.0)

    def _rumbo_valido(self, a: str, nuevo: float) -> bool:
        """Mantiene el orden de los accesos y al menos 30 grados entre vecinos."""
        otros = {b: x.rumbo for b, x in self.estado.inter.accesos.items() if b != a}
        if any(abs((nuevo - r + 180) % 360 - 180) < 30 for r in otros.values()):
            return False
        antes = sorted(otros, key=lambda b: (otros[b] - self.estado.inter.accesos[a].rumbo) % 360)
        return antes == sorted(otros, key=lambda b: (otros[b] - nuevo) % 360)

    # --- menú contextual ------------------------------------------------------------------
    def contextMenuEvent(self, e):
        p = self._mundo(e.pos())
        c = self._control_en(e.pos())
        menu = QMenu(self)
        donde = self.acceso_en(p)
        if c and c.tipo == "isla":
            self._menu_isla(menu, c.indice)
        elif donde:
            self.estado.seleccionar(donde[0])
            self._menu_acceso(menu, *donde)
        else:
            self._menu_general(menu, p)
        menu.exec(e.globalPos())

    def _accion(self, menu, texto, funcion, marcada=None):
        def ejecutar():
            funcion()
            self.estado.confirmar()

        accion = menu.addAction(texto)
        if marcada is not None:
            accion.setCheckable(True)
            accion.setChecked(marcada)
        accion.triggered.connect(ejecutar)

    def _menu_acceso(self, menu, a, i):
        inter = self.estado.inter
        acc = inter.accesos[a]
        if i is not None:
            menu.addSection(f"Carril {a}{i + 1}")
            for g in edicion.giros_posibles(inter, a):
                self._accion(
                    menu, edicion.rotulo_giro(a, g),
                    lambda g=g: edicion.alternar_giro(inter, a, i, g), g in acc.carriles[i].giros,
                )
        menu.addSection(f"Acceso {NOMBRE_ACCESO[a]}")
        self._accion(menu, "Agregar carril de entrada", lambda: edicion.agregar_carril(inter, a))
        self._accion(menu, "Quitar carril de entrada", lambda: edicion.quitar_carril(inter, a))
        self._accion(menu, "Agregar carril de salida",
                     lambda: edicion.cambiar_salidas(inter, a, acc.carriles_salida + 1))
        self._accion(menu, "Quitar carril de salida",
                     lambda: edicion.cambiar_salidas(inter, a, acc.carriles_salida - 1))
        self._accion(menu, "Cebra peatonal",
                     lambda: setattr(acc.cebra, "existe", not acc.cebra.existe), acc.cebra.existe)
        self._accion(menu, "Quitar este acceso", lambda: edicion.quitar_acceso(inter, a))

    def _menu_general(self, menu, p):
        inter = self.estado.inter
        for a in ACCESOS:
            if a not in inter.accesos:
                self._accion(menu, f"Agregar acceso {NOMBRE_ACCESO[a]}",
                             lambda a=a: self._agregar_acceso(a))
        x, y = round(float(p[0]), 1), round(float(p[1]), 1)
        self._accion(menu, "Agregar isla rectangular", lambda: inter.islas.append(Isla(x, y)))
        self._accion(menu, "Agregar isla triangular",
                     lambda: inter.islas.append(Isla(x, y, 4, 4, 0, "triangular")))

    def _agregar_acceso(self, a):
        antes = self.estado.inter.a_dict()
        edicion.agregar_acceso(self.estado.inter, a)
        try:
            self.estado.inter.validar()
        except ErrorDeDatos as e:
            if "30 grados" in str(e):
                self.estado.inter = type(self.estado.inter).de_dict(antes)
                QToolTip.showText(self.cursor().pos(), "No hay espacio: gire antes otro acceso.", self)

    def _menu_isla(self, menu, i):
        isla = self.estado.inter.islas[i]

        def pedir(campo, titulo, minimo, maximo):
            v, ok = QInputDialog.getDouble(
                self, "Isla", titulo, getattr(isla, campo), minimo, maximo, 1,
                Qt.WindowType.Dialog, 0.5,
            )
            if ok:
                setattr(isla, campo, v)

        self._accion(menu, f"Largo: {isla.largo:.1f} m…", lambda: pedir("largo", "Largo (m)", 0.5, 60))
        self._accion(menu, f"Ancho: {isla.ancho:.1f} m…", lambda: pedir("ancho", "Ancho (m)", 0.3, 30))
        self._accion(menu, f"Rotación: {isla.rotacion:.0f}°…",
                     lambda: pedir("rotacion", "Rotación (grados)", -360, 360))
        self._accion(menu, "Eliminar isla", lambda: self.estado.inter.islas.pop(i))


