"""Glorieta: carriles del anillo, empalmes con los accesos y tramos que recorre cada movimiento.

Se circula en sentido antihorario alrededor de la isla central, como en Colombia. Los carriles del
anillo se numeran desde la isla (0) hacia afuera. Cada recorrido tiene tres partes: el empalme de entrada,
un arco por un solo carril del anillo y el empalme de salida.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .codificacion import BICI, GIRO_U, IZQUIERDA, MIXTO, clase_giro
from .modelo import ErrorDeDatos

HOLGURA = 1.0  # grados que quedan entre una entrada y la salida siguiente
PASO = 3.0  # grados entre dos vértices del arco dibujado


@dataclass
class Arco:
    """Parte de un recorrido que va por el anillo. Los ángulos son cartesianos, en grados."""

    carril: int
    inicio: float
    giro: float  # grados recorridos, en sentido antihorario
    s_ini: float = 0.0  # distancias desde la línea de detención
    s_fin: float = 0.0

    def avance(self, angulo: float) -> float:
        """Grados desde que se incorpora hasta que pasa por `angulo`."""
        d = (angulo - self.inicio) % 360
        return 0.0 if d > 360 - 1e-6 else d

    @property
    def fin(self) -> float:
        return self.inicio + self.giro

    def distancia(self, avance: float) -> float:
        return self.s_ini + (self.s_fin - self.s_ini) * avance / self.giro


class Anillo:
    def __init__(self, geo):
        self.geo, self.dato = geo, geo.inter.glorieta
        self.radios, r = [], self.dato.radio_isla
        for c in self.dato.carriles:
            self.radios.append(r + c.ancho / 2)
            r += c.ancho
        self.exterior = r

    # --- por qué carril circula cada movimiento -------------------------------------
    def carril_de(self, a: str, giro: str, i: int) -> int:
        """El carril de entrada del andén toma el exterior del anillo, el siguiente el que sigue, etc.

        Si el acceso tiene un solo carril mixto, su izquierda y su giro en U van por el interior.
        """
        carriles, ultimo = self.geo.inter.accesos[a].carriles, len(self.radios) - 1
        if carriles[i].tipo == BICI:
            return ultimo
        if carriles[i].tipo == MIXTO and sum(c.tipo == MIXTO for c in carriles) == 1:
            return 0 if clase_giro(a, giro) in (IZQUIERDA, GIRO_U) else ultimo
        afuera = sum(c.tipo != BICI for c in carriles[i + 1:])
        return max(0, ultimo - afuera)

    def salida_de(self, k: int, posibles: list[int]) -> int:
        """Carril de salida que corresponde al carril `k` del anillo, también contado desde afuera."""
        return posibles[max(0, len(posibles) - len(self.radios) + k)]

    # --- empalmes -------------------------------------------------------------------
    def ajustar(self) -> None:
        """Radio de cada esquina: el pedido o el mayor que cabe entre los dos accesos."""
        geo = self.geo
        for g in geo.accesos.values():
            g.esquina = self.exterior
        curvas = {a: [(0.0, 0.0, 0.0)] * 2 for a in geo.accesos}
        self.bordillos: dict[tuple[str, int], np.ndarray] = {}
        self.angulos: dict[tuple[str, int], float] = {}
        for a in geo.orden:
            b, theta = geo.siguiente(a), geo.angulo_a_siguiente(a)
            radio = max(0.5, geo.inter.accesos[b].radio_esquina)
            while self._apertura(b, 0, radio) + self._apertura(a, 1, radio) > theta - HOLGURA:
                radio *= 0.9
                if radio < 0.5:
                    raise ErrorDeDatos(
                        f"Los accesos {a} y {b} no caben uno al lado del otro en el anillo. Amplíe el radio "
                        "de la isla central, separe los accesos o reduzca sus carriles.")
            for c, lado in ((b, 0), (a, 1)):
                t, angulo, puntos = _empalme(self._borde(c, lado), radio, self.exterior)
                curvas[c][lado] = (self.exterior, t - self.exterior, radio)
                self.bordillos[c, lado] = self._al_plano(c, lado, puntos)
                self.angulos[c, lado] = angulo
        for a, g in geo.accesos.items():
            g.curvas = tuple(curvas[a])
            g.tangente = g.anden = max(self.exterior, *(c[0] + c[1] for c in g.curvas))

    def _borde(self, a: str, lado: int) -> float:
        g = self.geo.accesos[a]
        return -g.borde_salida if lado else g.borde_entrada

    def _apertura(self, a: str, lado: int, radio: float) -> float:
        """Ángulo, desde el eje del acceso, hasta donde llegan el bordillo y los carriles de ese lado."""
        g, borde = self.geo.accesos[a], self._borde(a, lado)
        carriles = g.salidas if lado else g.carriles
        lineas = [(borde, radio, self.exterior)]
        n, m = len(carriles), len(self.radios)
        for j, (d, _) in enumerate(carriles):
            x = -d if lado else d
            lineas.append((x, radio + borde - x, self.radios[max(0, m - n + j)]))
        return max(_empalme(*x)[1] for x in lineas)

    def _al_plano(self, a: str, lado: int, puntos: np.ndarray) -> np.ndarray:
        g, signo = self.geo.accesos[a], -1 if lado else 1
        return puntos[:, :1] * g.u + signo * puntos[:, 1:] * g.r

    def _rumbo(self, a: str) -> float:
        return 90.0 - self.geo.inter.accesos[a].rumbo

    # --- recorridos -----------------------------------------------------------------
    def recorrido(self, a: str, giro: str, i: int, b: str, j: int):
        """Puntos entre la línea de detención y la salida, tramo del anillo y radio mínimo."""
        k = self.carril_de(a, giro, i)
        rho = self.radios[k]
        ga, gb = self.geo.accesos[a], self.geo.accesos[b]
        partes, angulos, minimo = [], [], rho
        for c, g, lado, d in ((a, ga, 0, ga.carriles[i][0]), (b, gb, 1, -gb.salidas[j][0])):
            radio = g.curvas[lado][2] + self._borde(c, lado) - d
            _, angulo, puntos = _empalme(d, radio, rho)
            partes.append(self._al_plano(c, lado, puntos))
            angulos.append(self._rumbo(c) + (-angulo if lado else angulo))
            minimo = min(minimo, radio)
        inicio, giro_total = angulos[0], (angulos[1] - angulos[0]) % 360
        x = np.radians(inicio + np.linspace(0, giro_total, max(2, math.ceil(giro_total / PASO)) + 1))
        arco = rho * np.stack([np.cos(x), np.sin(x)], -1)
        medio = [*partes[0], *arco[1:-1], *partes[1][::-1]]
        # Posición, dentro de `medio`, de los extremos del arco: sirve para medir las distancias.
        extremos = len(partes[0]) - 1, len(partes[0]) + len(arco) - 2
        return medio, Arco(k, inicio % 360, giro_total), extremos, minimo

    def contorno(self, a: str) -> list[np.ndarray]:
        """Bordillos desde la salida del acceso `a` hasta la entrada del siguiente, en sentido horario."""
        b = self.geo.siguiente(a)
        ini, fin = self._rumbo(a) - self.angulos[a, 1], self._rumbo(b) + self.angulos[b, 0]
        x = np.radians(ini - np.linspace(0, (ini - fin) % 360, 16)[1:-1])
        arco = self.exterior * np.stack([np.cos(x), np.sin(x)], -1)
        return [*self.bordillos[a, 1], *arco, *self.bordillos[b, 0][::-1]]

    def circulante(self, a: str, flujos: dict[tuple[str, str, str], float]) -> float:
        """Flujo que pasa por el anillo frente a la entrada `a`. `flujos` va por acceso, giro y tipo."""
        frente = self._rumbo(a) + self.angulos[a, 0]
        vistos, total = set(), 0.0
        for t in self.geo.trayectorias:
            clave = t.acceso, t.giro, t.tipo
            if t.acceso != a and clave not in vistos and t.arco.avance(frente) < t.arco.giro:
                vistos.add(clave)
                total += flujos.get(clave, 0.0)
        return total


def _empalme(d: float, radio: float, rho: float):
    """Arco tangente a la recta de un acceso, a la distancia `d` del eje, y al círculo de radio `rho`.

    Devuelve la distancia al centro donde deja la recta, el ángulo donde toca el círculo, medido desde el
    eje, y sus puntos en ejes (t, desvío).
    """
    if rho <= abs(d) + 0.1:
        raise ErrorDeDatos("Un acceso es más ancho que el anillo. Amplíe el radio de la isla central o "
                           "reduzca los carriles y el separador de ese acceso.")
    t = math.sqrt((rho + radio) ** 2 - (d + radio) ** 2)
    angulo = math.atan2(d + radio, t)
    x = np.linspace(-math.pi / 2, angulo - math.pi, 13)
    puntos = np.array([t, d + radio]) + radio * np.stack([np.cos(x), np.sin(x)], -1)
    return t, math.degrees(angulo), puntos


def capacidad_cediendo(circulante: float) -> float:
    """Capacidad por carril de una entrada sin semáforo, en ADE/h: HCM, ecuación 22-1.

    La ecuación es para una entrada y un anillo de un carril. Aquí se usa también con más carriles, con
    todo el flujo que circula, y queda del lado seguro.
    """
    return 1380 * math.exp(-0.00102 * circulante)
