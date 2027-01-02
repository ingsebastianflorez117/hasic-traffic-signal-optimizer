"""Dibujo de la intersección como lista de formas que la página convierte en SVG.

Es el mismo dibujo de gui/lienzo.py. Las coordenadas van en metros, con el eje y hacia abajo.

    ["p", puntos, relleno, borde]                    polígono
    ["l", puntos, color, ancho, discontinua]         línea
    ["c", x, y, radio, relleno, borde]               círculo
    ["t", x, y, texto, alto, negrita, acceso, color] texto; acceso si rotula una vía
    ["r", x, y, dx, dy, texto, alto, negrita, acceso] texto junto al punto (x, y), hacia (dx, dy)
    ["s", x, y]                                      semáforo
"""

from __future__ import annotations

import numpy as np

from ..core.codificacion import BICI, CANAL, CICLO, NOMBRE_ACCESO
from ..core.conflictos import puntos_de_conflicto
from ..core.geometria import Geometria
from ..gui.controles import controles_de_acceso, controles_de_islas
from ..utils import planta as gr

BLANCO = "#ffffff"


class Escena:
    def __init__(self, geo: Geometria, elegido: str, ver_conflictos: bool = False):
        self.geo, self.formas = geo, []
        inter = geo.inter
        self._poligono(geo.contorno(), gr.CALZADA, gr.TINTA)
        for a, g in geo.accesos.items():
            self._acceso(a, g, inter.accesos[a])
        for franja in geo.anillo.senda() if geo.anillo else []:
            self._poligono(franja, gr.COLOR_CARRIL[BICI])
        for linea in gr.lineas_del_anillo(geo):
            self._linea(linea, BLANCO, 0.12, True)
        for n in geo.nacimientos:
            self._poligono(n.sobrante, gr.COLOR_ISLA["separator"], gr.TINTA)
        for isla in geo.islas:
            self._poligono(gr.puntos_isla(isla), *gr.color_isla(isla))
        for que, *dato in gr.marcas(geo):
            (self._poligono if que == "p" else self._linea)(*dato)
        if ver_conflictos:
            if inter.complejo:
                nucleo = geo.contorno(nucleo=True)
                self._linea([*nucleo, nucleo[0]], gr.AMARILLO, 0.25, True)
            for t in geo.trayectorias:
                self._linea(t.puntos, BLANCO, 0.12)
            for n in geo.nacimientos:
                self._linea(n.linea, BLANCO, 0.12)
            for p in puntos_de_conflicto(geo):
                letra = {"cruce": "X", "convergencia": "M", "divergencia": "D"}.get(p.tipo) if inter.complejo else None
                k = 1.6 if geo.anillo else 1.0  # la glorieta es más grande y se ve más pequeña
                self._circulo((p.x, p.y), 0.55 * k if letra else 0.45 * k, gr.COLOR_PUNTO[p.tipo], BLANCO)
                if letra:
                    self.formas.append(["t", _r(p.x), _r(-p.y), letra, 0.62 * k, True, None, BLANCO])
        controles = controles_de_islas(inter)
        if elegido in geo.accesos:
            controles += controles_de_acceso(geo, elegido)
        self.controles = [
            {"tipo": c.tipo, "indice": c.indice, "x": _r(c.x), "y": _r(-c.y), "ayuda": c.ayuda}
            for c in controles
        ]
        self.radio = max(g.detencion for g in geo.accesos.values()) + 36

    def _acceso(self, a, g, acc) -> None:
        lejos = g.lejos
        for zona, color in gr.carriles_exclusivos(self.geo, g):
            self._poligono(zona, color)
        if g.carriles and g.salidas:
            if acc.separador_dibujado:  # el espacio entre calzadas; el separador es una isla
                for d in g.medio:
                    self._linea([g.punto(g.detencion, d), g.punto(lejos, d)], gr.AMARILLO, 0.15)
            elif acc.separador > 0:
                for t0, t1 in gr.tramos_separador(g, acc):
                    self._poligono(gr.esquinas_rectangulo(g, t0, t1, *g.medio), gr.SEPARADOR, gr.TINTA)
            else:
                self._linea([g.punto(g.detencion, g.eje), g.punto(lejos, g.eje)], gr.AMARILLO, 0.15, g.ciclo_central)
        for linea, discontinua in gr.lineas_de_carril(self.geo, g):
            self._linea(linea, BLANCO, 0.12, discontinua)
        if g.carriles:
            self._poligono(gr.linea_de_detencion(g, acc), BLANCO)
            for (desvio, _), carril in zip(g.carriles, acc.carriles):
                for linea in gr.flechas_carril(g, desvio, carril.giros, gr.inicio_flechas(self.geo, g, desvio)):
                    self._flecha(linea)
        for desvio, _ in g.salidas:
            self._flecha(np.array(
                [g.punto(g.detencion + 14, desvio), g.punto(g.detencion + 18, desvio)]))
        complejo = self.geo.inter.complejo
        if g.cebra_ini is not None:
            for f in gr.franjas_cebra(g, gr.extremos_cebra(g, acc.cebra) if complejo else None):
                self._poligono(f, BLANCO)
            for f in gr.franjas_ciclo(g):
                self._poligono(f, gr.COLOR_CARRIL[BICI], BLANCO)
            t = (g.cebra_ini + g.cebra_fin) / 2
            if complejo:
                for p in g.partes:  # código de cada parte del cruce, del lado de la intersección
                    if p.clase == CANAL:
                        via = g.via_canal
                        x, y = via.punto(via.s_cruce + via.ancho_cruce / 2 + 1.0, via.ancho / 2)
                        self.formas.append(["t", _r(x), _r(-y), p.codigo, 1.15, True, None, BLANCO])
                        continue
                    medio = g.lado_cebra[0] + (p.ini + p.fin) / 2
                    en = g.ciclo_ini + (g.ciclo_fin - g.ciclo_ini) / 2 if p.clase == CICLO else g.banda_ini - 1.0
                    self.formas.append(["t", *(_r(x) for x in g.punto(en, medio) * [1, -1]), p.codigo, 1.15, True,
                                        None, BLANCO])
                fin = max(g.lado_cebra[1], gr.extremos_cebra(g, acc.cebra)[1])
                self._rotulo(g.punto(t, fin + 0.8), g.r, gr.rotulo_cebra(self.geo, a), 1.5)
            else:
                self._texto(g.punto(t, g.lado_cebra[1] + 5), gr.rotulo_cebra(self.geo, a), 1.5)
        if complejo:
            for p in gr.posiciones_semaforos(self.geo, a):
                self.formas.append(["s", _r(p[0]), _r(-p[1])])
            self._rotulo(g.punto(g.detencion + 20, g.borde_entrada + 1.5), g.r, NOMBRE_ACCESO[a], 2.6, True, a)
            return
        for p in gr.posiciones_semaforos(self.geo, a):
            self._circulo(p, 0.8, gr.TINTA, BLANCO)
            self._circulo(p, 0.4, gr.VERDE)
        self._texto(g.punto(g.detencion + 24, g.borde_entrada + 5), NOMBRE_ACCESO[a], 2.6, True, a)

    def _poligono(self, pts, relleno, borde=None) -> None:
        self.formas.append(["p", _puntos(pts), relleno, borde])

    def _linea(self, pts, color, ancho, discontinua=False) -> None:
        self.formas.append(["l", _puntos(pts), color, ancho, discontinua])

    def _circulo(self, p, r, relleno, borde=None) -> None:
        self.formas.append(["c", _r(p[0]), _r(-p[1]), r, relleno, borde])

    def _flecha(self, linea) -> None:
        self._linea(linea, BLANCO, 0.22)
        d = linea[-1] - linea[-2]
        d = d / np.linalg.norm(d)
        n = np.array([-d[1], d[0]])
        self._poligono([linea[-1] + d * 0.7, linea[-1] + n * 0.4, linea[-1] - n * 0.4], BLANCO)

    def _rotulo(self, p, hacia, s, alto, negrita=False, acceso=None) -> None:
        """Texto junto a un borde: la página lo pone del lado `hacia` y lo separa de los demás."""
        self.formas.append(["r", _r(p[0]), _r(-p[1]), _r(hacia[0]), _r(-hacia[1]), s, alto, negrita, acceso])

    def _texto(self, p, s, alto, negrita=False, acceso=None) -> None:
        self.formas.append(["t", _r(p[0]), _r(-p[1]), s, alto, negrita, acceso])


def _r(v) -> float:
    return round(float(v), 3)


def _puntos(pts) -> list[list[float]]:
    return [[_r(p[0]), _r(-p[1])] for p in pts]
