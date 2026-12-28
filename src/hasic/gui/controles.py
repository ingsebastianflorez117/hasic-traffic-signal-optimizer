"""Controladores del dibujo: dónde están y qué cambian al arrastrarlos. No depende de Qt."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..core.geometria import Geometria
from ..core.modelo import Interseccion


@dataclass
class Control:
    tipo: str
    x: float
    y: float
    indice: int = 0
    ayuda: str = ""


def _redondear(v: float, paso: float, minimo: float, maximo: float) -> float:
    return round(min(maximo, max(minimo, round(v / paso) * paso)), 3)


def controles_de_islas(inter: Interseccion) -> list[Control]:
    return [Control("isla", isla.x, isla.y, i, "Arrastre para mover la isla")
            for i, isla in enumerate(inter.islas)]


def controles_de_acceso(geo: Geometria, a: str) -> list[Control]:
    g, acc = geo.accesos[a], geo.inter.accesos[a]
    lista = []

    def poner(tipo, p, ayuda, i=0):
        lista.append(Control(tipo, float(p[0]), float(p[1]), i, ayuda))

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
    return lista


def mover_control(inter: Interseccion, geo: Geometria, a: str, c: Control, p: np.ndarray) -> None:
    """Lleva al modelo la posición a la que se arrastró un controlador del acceso `a`."""
    if c.tipo == "isla":
        isla = inter.islas[c.indice]
        isla.x, isla.y = _redondear(p[0], 0.25, -80, 80), _redondear(p[1], 0.25, -80, 80)
        return
    acc, g = inter.accesos[a], geo.accesos[a]
    t, d = float(p @ g.u), float(p @ g.r)
    if c.tipo == "rumbo":
        nuevo = round(math.degrees(math.atan2(p[0], p[1])) / 5) * 5 % 360
        if _rumbo_valido(inter, a, nuevo):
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


def _rumbo_valido(inter: Interseccion, a: str, nuevo: float) -> bool:
    """Mantiene el orden de los accesos y al menos 30 grados entre vecinos."""
    otros = {b: x.rumbo for b, x in inter.accesos.items() if b != a}
    if any(abs((nuevo - r + 180) % 360 - 180) < 30 for r in otros.values()):
        return False
    antes = sorted(otros, key=lambda b: (otros[b] - inter.accesos[a].rumbo) % 360)
    return antes == sorted(otros, key=lambda b: (otros[b] - nuevo) % 360)


def acceso_en(geo: Geometria, p: np.ndarray) -> tuple[str, int | None] | None:
    """Acceso bajo el punto y, si aplica, el índice del carril de entrada."""
    for a, g in geo.accesos.items():
        t, d = float(p @ g.u), float(p @ g.r)
        if t > g.esquina and g.borde_salida - 1 <= d <= g.borde_entrada + 1:
            for i, (desvio, ancho) in enumerate(g.carriles):
                if abs(d - desvio) <= ancho / 2:
                    return a, i
            return a, None
    return None
