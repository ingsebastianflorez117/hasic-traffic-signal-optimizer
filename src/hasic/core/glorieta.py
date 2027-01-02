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
CEBRA_MAS_CERCANA = 1.0  # m del anillo a la cebra
ANCHO_SENDA = 2.0  # m de la senda ciclista exterior
# Capacidad de una entrada que cede el paso, por carril: c = A·e^(-B·vc), en ADE/h. La clave es
# (carriles de entrada, carriles del anillo, "derecha" o "izquierda"), con dos carriles como máximo.
COEFICIENTES = {
    "hcm2010": {  # NCHRP 672 y HCM 2010
        (1, 1, "derecha"): (1130, 0.00100), (2, 1, "derecha"): (1130, 0.00100),
        (2, 1, "izquierda"): (1130, 0.00100), (1, 2, "derecha"): (1130, 0.00070),
        (2, 2, "derecha"): (1130, 0.00070), (2, 2, "izquierda"): (1130, 0.00075),
    },
    "hcm6": {
        (1, 1, "derecha"): (1380, 0.00102), (2, 1, "derecha"): (1420, 0.00091),
        (2, 1, "izquierda"): (1420, 0.00091), (1, 2, "derecha"): (1420, 0.00085),
        (2, 2, "derecha"): (1420, 0.00085), (2, 2, "izquierda"): (1350, 0.00092),
    },
}


@dataclass
class Seccion:
    """Tramo del anillo entre la entrada de un acceso y la salida del siguiente (INVIAS 2008, 6.3.1.3)."""

    acceso: str
    siguiente: str
    ancho: float  # W
    largo: float  # L, entre los separadores de los dos accesos, por el eje del anillo
    entrada: float  # e = (e1 + e2) / 2
    demanda: float  # vehículos mixtos por hora que pasan por el tramo

    @property
    def relacion(self) -> float:
        return self.ancho / self.largo

    @property
    def capacidad(self) -> float:
        """Qp = 160·W·(1 + e/W) / (1 + W/L), la fórmula de Wardrop, en vehículos mixtos por hora."""
        return 160 * self.ancho * (1 + self.entrada / self.ancho) / (1 + self.relacion)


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
        carriles = carriles[:len(carriles) - self.geo.accesos[a].canal]  # los del canal no entran al anillo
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
        """Radio de cada bordillo: el pedido o el mayor que cabe entre los dos accesos."""
        geo = self.geo
        for g in geo.accesos.values():
            g.esquina = self.exterior
        curvas = {a: [(0.0, 0.0, 0.0)] * 2 for a in geo.accesos}
        self.bordillos: dict[tuple[str, int], np.ndarray] = {}
        self.angulos: dict[tuple[str, int], float] = {}
        for a in geo.orden:
            b, theta = geo.siguiente(a), geo.angulo_a_siguiente(a)
            entra, sale = self.radio_pedido(b, 0), self.radio_pedido(a, 1)
            while self._apertura(b, 0, entra) + self._apertura(a, 1, sale) > theta - HOLGURA:
                entra, sale = entra * 0.9, sale * 0.9
                if min(entra, sale) < 0.5:
                    raise ErrorDeDatos(
                        f"Los accesos {a} y {b} no caben uno al lado del otro en el anillo. Amplíe el radio "
                        "de la isla central, separe los accesos o reduzca sus carriles.")
            for c, lado, radio in ((b, 0, entra), (a, 1, sale)):
                t, angulo, puntos = _empalme(self._borde(c, lado), radio, self.exterior)
                curvas[c][lado] = (self.exterior, t - self.exterior, radio)
                self.bordillos[c, lado] = self._al_plano(c, lado, puntos)
                self.angulos[c, lado] = angulo
        for a, g in geo.accesos.items():
            g.curvas = tuple(curvas[a])
            g.tangente = max(self.exterior, *(c[0] + c[1] for c in g.curvas))
            # La cebra puede quedar dentro de la curva: siempre va a la distancia que dice el JSON.
            g.anden = min(g.tangente, self.exterior + CEBRA_MAS_CERCANA)

    def radio_pedido(self, a: str, lado: int) -> float:
        """Radio de la entrada (0) o la salida (1) de un acceso, antes de comprobar si cabe."""
        accesos = self.geo.inter.accesos
        propio = accesos[a].radio_salida if lado else accesos[a].radio_entrada
        esquina = accesos[self.geo.siguiente(a) if lado else a].radio_esquina
        return max(0.5, esquina if propio is None else propio)

    def _borde(self, a: str, lado: int) -> float:
        g = self.geo.accesos[a]
        return -g.borde_salida if lado else g.borde_principal

    def _apertura(self, a: str, lado: int, radio: float) -> float:
        """Ángulo, desde el eje del acceso, hasta donde llegan el bordillo y los carriles de ese lado."""
        g, borde = self.geo.accesos[a], self._borde(a, lado)
        carriles = g.salidas if lado else g.carriles[:len(g.carriles) - g.canal]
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

    def contorno(self, a: str, canales: bool = True) -> list[np.ndarray]:
        """Bordillos desde la salida del acceso `a` hasta la entrada del siguiente, en sentido horario.

        Si la derecha de ese acceso tiene canal, el bordillo es el de afuera del canal.
        """
        b = self.geo.siguiente(a)
        if canales and (via := self.geo.accesos[b].via_canal):
            return [via.punto(s, 0.0) for s in np.linspace(abs(via.giro) * via.medio, 0, 25)]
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
            if t.arco and t.acceso != a and clave not in vistos and t.arco.avance(frente) < t.arco.giro:
                vistos.add(clave)
                total += flujos.get(clave, 0.0)
        return total

    def secciones(self, flujos: dict[tuple[str, str, str], float]) -> list[Seccion]:
        """Un tramo de entrecruzamiento por cada entrada, en sentido antihorario."""
        geo, lista = self.geo, []
        ancho = sum(c.ancho for c in self.dato.carriles)
        medio = self.dato.radio_isla + ancho / 2
        for b in geo.orden:
            a = geo.siguiente(b)  # se circula en contra del orden de los rumbos: de `a` hacia `b`
            aa, ab = geo.inter.accesos[a], geo.inter.accesos[b]
            if not aa.carriles or not ab.lista_salidas():
                continue
            largo = math.radians(geo.angulo_a_siguiente(b)) * medio - (aa.separador + ab.separador) / 2
            e1 = sum(c.ancho for i, c in enumerate(aa.carriles) if not geo.va_por_el_canal(a, i) and not (self.dato.senda_bici and c.tipo == BICI))
            entran = {(t.acceso, t.giro, t.tipo) for t in geo.trayectorias if t.arco and t.acceso == a}
            demanda = self.circulante(a, flujos) + sum(flujos.get(k, 0.0) for k in entran)
            lista.append(Seccion(a, b, ancho, max(largo, 0.1), (e1 + ancho) / 2, demanda))
        return lista

    # --- senda ciclista ---------------------------------------------------------------
    def _cruce_de_senda(self, a: str) -> float:
        """Distancia del centro a la que la senda cruza un acceso: junto a la cebra, del lado del anillo."""
        g = self.geo.accesos[a]
        lejos = g.detencion if g.cebra_ini is None else g.cebra_ini
        return max(self.exterior + ANCHO_SENDA / 2, lejos - ANCHO_SENDA / 2 - 0.5)

    def _lados(self, a: str) -> tuple[np.ndarray, np.ndarray]:
        """Extremos del cruce de la senda en un acceso: el del lado de la salida y el de la entrada."""
        g, t = self.geo.accesos[a], self._cruce_de_senda(a)
        fuera = ANCHO_SENDA / 2 + 0.5
        entra, sale = (ensanche(t, *c) for c in g.curvas)
        return g.punto(t, g.borde_salida - sale - fuera), g.punto(t, g.borde_entrada + entra + fuera)

    def _entre_accesos(self, a: str, b: str) -> list[np.ndarray]:
        """Senda desde el lado de la entrada de `a` hasta el lado de la salida de `b`, en sentido antihorario."""
        p, q = self._lados(a)[1], self._lados(b)[0]
        x0, x1 = (math.atan2(v[1], v[0]) for v in (p, q))
        giro = (x1 - x0) % (2 * math.pi)
        k = np.linspace(0, 1, max(2, math.ceil(math.degrees(giro) / PASO)) + 1)
        radio = np.hypot(*p) + (np.hypot(*q) - np.hypot(*p)) * k
        return list(radio[:, None] * np.stack([np.cos(x0 + giro * k), np.sin(x0 + giro * k)], -1))

    def por_la_senda(self, a: str, d: float, b: str, fin: float) -> list[np.ndarray]:
        """Recorrido de una bicicleta, por fuera del anillo, desde el desvío `d` de `a` hasta el `fin` de `b`."""
        ga, gb = self.geo.accesos[a], self.geo.accesos[b]
        orden = [*reversed(self.geo.orden)]
        puntos, c = [ga.punto(self._cruce_de_senda(a), d)], a
        while True:
            siguiente = orden[(orden.index(c) + 1) % len(orden)]
            puntos += self._entre_accesos(c, siguiente)
            c = siguiente
            if c == b:
                return [*puntos, gb.punto(self._cruce_de_senda(b), fin)]

    def senda(self) -> list[np.ndarray]:
        """Franjas de la senda ciclista: una por cada lado del anillo y una por cada cruce."""
        if not self.dato.senda_bici:
            return []
        lineas = []
        for a in self.geo.accesos:
            b = next(x for x in self.geo.orden if self.geo.siguiente(x) == a)
            lineas += [np.array(self._entre_accesos(a, b)), np.array(self._lados(a))]
        return [franja(x, ANCHO_SENDA) for x in lineas]


def franja(linea: np.ndarray, ancho: float) -> np.ndarray:
    d = np.gradient(linea, axis=0)
    n = np.stack([-d[:, 1], d[:, 0]], -1) / np.hypot(*d.T)[:, None] * ancho / 2
    return np.concatenate([linea + n, (linea - n)[::-1]])


def ensanche(t: float, esquina: float, tangente: float, radio: float) -> float:
    """Cuánto se abre el bordillo a la distancia t por efecto de la curva de la esquina."""
    falta = esquina + tangente - t
    if falta <= 0 or radio <= 0:
        return 0.0
    falta = min(falta, radio)
    return radio - math.sqrt(radio**2 - falta**2)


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


def coeficientes(modelo: str, entran: int, anillo: int, derecha: bool) -> tuple[float, float]:
    """A y B de c = A·e^(-B·vc) para un carril de entrada.

    El HCM llega hasta dos carriles de entrada y dos en el anillo. Con más se usan los de dos.
    """
    entran, anillo = min(max(entran, 1), 2), min(anillo, 2)
    return COEFICIENTES[modelo][entran, anillo, "derecha" if derecha or entran == 1 else "izquierda"]


def capacidad_cediendo(circulante: float, a: float, b: float) -> float:
    """Capacidad de un carril de entrada sin semáforo, en ADE/h, por aceptación de brechas."""
    return a * math.exp(-b * circulante)
