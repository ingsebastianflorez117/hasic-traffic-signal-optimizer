"""Colores y formas de la planta que comparten las figuras, la ventana y la versión web."""

from __future__ import annotations

import math

import numpy as np

from ..core.codificacion import BICI, BRT, clase_giro
from ..core.entretiempos import largos_de_tramos, longitud_cruce
from ..core.geometria import Geometria

TINTA, TINTA_SUAVE, GUIA = "#1f2328", "#59636e", "#d9dde2"
CALZADA, ANDEN, SEPARADOR = "#6b7178", "#eef0ea", "#b9c6a7"
VERDE, AMARILLO, ROJO, DESPEJE = "#2e9e5b", "#f2b705", "#cf4040", "#e9a3a3"
VERDE_CLARO = "#a9d9bc"
INTERMITENTE = 2  # s al final del verde peatonal; máximo del Manual 2024, 4.6.5
COLOR_CARRIL = {BRT: "#c62828", BICI: "#1565c0"}  # los mixtos conservan el color de la calzada
COLOR_ISLA = {"island": "#b9c6a7", "separator": "#9a9489", "refuge": "#f0d48a"}
NOMBRE_ISLA = {"island": "Isla", "separator": "Separador", "refuge": "Refugio peatonal"}
COLOR_PUNTO = {
    "cruce": "#cf4040",
    "convergencia": "#eb8a1c",
    "divergencia": "#0f8b8d",
    "proximidad": "#8b5fc7",
    "peatonal": "#2a78d6",
}


def esquinas_rectangulo(g, t0, t1, d0, d1) -> np.ndarray:
    return np.array([g.punto(t0, d0), g.punto(t0, d1), g.punto(t1, d1), g.punto(t1, d0)])


def carriles_exclusivos(g) -> list[tuple[np.ndarray, str]]:
    """Superficie y color de los carriles BRT y bici de un acceso, de entrada y de salida."""
    lista = []
    for carriles, tipos in ((g.carriles, g.tipos), (g.salidas, g.tipos_salida)):
        for (d, ancho), tipo in zip(carriles, tipos):
            if tipo in COLOR_CARRIL:
                zona = esquinas_rectangulo(g, g.detencion, g.lejos, d - ancho / 2, d + ancho / 2)
                lista.append((zona, COLOR_CARRIL[tipo]))
    return lista


def lineas_del_anillo(geo: Geometria) -> list[np.ndarray]:
    """Líneas que separan los carriles del anillo."""
    if not geo.anillo:
        return []
    x = np.linspace(0, 2 * math.pi, 121)
    circulo = np.stack([np.cos(x), np.sin(x)], -1)
    bordes = [r + c.ancho / 2 for r, c in zip(geo.anillo.radios, geo.inter.glorieta.carriles)]
    return [b * circulo for b in bordes[:-1]]


def extremos_cebra(g, cebra) -> tuple[float, float]:
    """Extremos dibujados: los medidos o los de la longitud ingresada, centrada en la calzada."""
    ini, fin = g.lado_cebra
    if not cebra.longitud:
        return ini, fin
    centro = (ini + fin) / 2
    return centro - cebra.longitud / 2, centro + cebra.longitud / 2


def rotulo_cebra(geo: Geometria, a: str) -> str:
    """Ancho por longitud, o por cada tramo si un refugio divide el cruce: 4.0 × (8.3 + 8.4) m."""
    ancho = geo.inter.accesos[a].cebra.ancho
    tramos = largos_de_tramos(geo, a)
    if not geo.inter.complejo or len(tramos) == 1:
        return f"{ancho:.1f} × {longitud_cruce(geo, a):.1f} m"
    return f"{ancho:.1f} × ({' + '.join(f'{x:.1f}' for x in tramos)}) m"


def franjas_cebra(g, extremos=None) -> list[np.ndarray]:
    """Franjas de 0,40 m separadas 0,40 m a lo ancho del cruce."""
    ini, fin = extremos or g.lado_cebra
    n = max(1, int((fin - ini) / 0.8))
    margen = (fin - ini - (n * 0.8 - 0.4)) / 2
    return [
        esquinas_rectangulo(
            g, g.cebra_ini, g.cebra_fin, ini + margen + k * 0.8, ini + margen + k * 0.8 + 0.4
        )
        for k in range(n)
    ]


def flechas_carril(g, desvio: float, giros, t: float) -> list[np.ndarray]:
    """Líneas de las flechas de un carril, como polilíneas que terminan en la punta."""
    lineas = []
    base = g.punto(t + 4.0, desvio)
    for giro in dict.fromkeys(clase_giro(g.nombre, x) for x in giros):
        if giro == "directo":
            lineas.append(np.array([base, g.punto(t, desvio)]))
        elif giro == "giro_u":
            lineas.append(
                np.array([base, g.punto(t + 1.2, desvio), g.punto(t + 1.2, desvio - 0.9),
                          g.punto(t + 2.6, desvio - 0.9)])
            )
        else:
            lado = 1.0 if giro == "derecha" else -1.0
            lineas.append(
                np.array([base, g.punto(t + 1.5, desvio), g.punto(t + 1.5, desvio + lado)])
            )
    return lineas


def puntos_isla(isla) -> np.ndarray:
    if isla.vertices:
        return np.array(isla.vertices, dtype=float)
    a, b = isla.largo / 2, isla.ancho / 2
    if isla.forma == "triangular":
        p = np.array([[-a, -b], [a, -b], [-a, b]])
    else:
        p = np.array([[-a, -b], [a, -b], [a, b], [-a, b]])
    r = math.radians(isla.rotacion)
    return p @ np.array([[math.cos(r), math.sin(r)], [-math.sin(r), math.cos(r)]]) + [
        isla.x, isla.y
    ]


def posiciones_semaforos(geo: Geometria, a: str) -> list[np.ndarray]:
    """Ubicación esquemática de las caras: junto a la línea de detención y sobre ménsula."""
    g, n = geo.accesos[a], geo.inter.accesos[a].caras_semaforo
    if not g.carriles or n < 1 or geo.inter.sin_semaforo(a):
        return []
    dentro = g.carriles[0][0] - g.carriles[0][1] / 2
    fuera = g.borde_entrada + 1.2
    return [
        g.punto(g.detencion + 0.4, fuera + (dentro - fuera) * (k / max(1, n - 1)) * 0.7)
        for k in range(n)
    ]


def tramos_separador(g, acc) -> list[tuple[float, float]]:
    lejos = g.lejos
    if g.cebra_ini is None:
        return [(g.detencion, lejos)]
    if acc.cebra.refugio:  # nariz de protección antes de la cebra
        return [(max(0.0, g.cebra_ini - 1.0), g.cebra_ini), (g.cebra_fin, lejos)]
    return [(g.cebra_fin, lejos)]
