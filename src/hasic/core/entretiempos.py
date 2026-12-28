"""Tiempos intermedios (entreverdes) según RILSA, numeral 2.5.

    tz = tü + tr - te

con tü el tiempo de sobrepaso, tr el de despeje y te el de entrada del que arranca.
Se aplican dos pisos: tü + tr >= amarillo + 1 (RILSA 2.5.2) y tz >= amarillo, para que
nadie reciba verde mientras el vehículo que termina todavía ve amarillo (criterio HASIC).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .codificacion import CODIGOS_PEATONALES, DIRECTO
from .conflictos import Grupo, PuntoConflicto
from .geometria import Geometria
from .modelo import Acceso, Parametros

GRAVEDAD = 9.8


@dataclass
class DetalleEntretiempo:
    """Cálculo del entretiempo para un punto de conflicto y un orden de paso."""

    despeja: str
    entra: str
    tipo: str
    carril_despeja: str
    carril_entra: str
    s0: float  # distancia básica de despeje
    longitud: float
    v_despeje: float
    tu: float
    tr: float
    se: float
    v_entrada: float
    te: float
    tz: float
    ajustado: bool  # rige alguno de los dos pisos ligados al amarillo

    @property
    def tz_redondeado(self) -> int:
        return redondear_arriba(self.tz)


def redondear_arriba(x: float) -> int:
    return max(0, math.ceil(x - 1e-6))


def amarillo(acc: Acceso, par: Parametros) -> int:
    """Duración del amarillo en segundos enteros, entre 3 y 5."""
    if par.metodo_amarillo == "cinematico":
        return min(5, max(3, redondear_arriba(amarillo_cinematico(acc, par))))
    return 3 if acc.velocidad <= 50 else 4 if acc.velocidad <= 60 else 5


def amarillo_cinematico(acc: Acceso, par: Parametros) -> float:
    """AM = TR + v / (2d + 2·g·i), en Valencia 2000, numeral 5.5.4.1."""
    v = acc.velocidad / 3.6
    return par.tiempo_reaccion + v / (
        2 * par.desaceleracion + 2 * GRAVEDAD * acc.pendiente / 100
    )


def tramos_cebra(geo: Geometria, a: str) -> list[tuple[float, float]]:
    """Tramos que el peatón cruza sin parar: uno, o dos si hay refugio en el separador."""
    g, acc = geo.accesos[a], geo.inter.accesos[a]
    largo = g.longitud_cebra
    if acc.cebra.refugio and acc.separador > 0 and g.carriles and g.salidas:
        ini = -acc.separador / 2 - g.lado_cebra[0]
        return [(0.0, ini), (ini + acc.separador, largo)]
    return [(0.0, largo)]


def longitud_cruce(geo: Geometria, a: str) -> float:
    """Longitud de la cebra: la que ingresó el usuario o la medida en el dibujo."""
    return geo.inter.accesos[a].cebra.longitud or geo.accesos[a].longitud_cebra


def verde_minimo_peatonal(geo: Geometria, a: str) -> int:
    """RILSA 2.7.4: 5 s y al menos la mitad del cruce.

    Con refugio: el tramo más largo, el refugio y la mitad del otro tramo.
    """
    par = geo.inter.parametros
    escala = longitud_cruce(geo, a) / geo.accesos[a].longitud_cebra
    tramos = [(f - i) * escala for i, f in tramos_cebra(geo, a)]
    if len(tramos) == 1:
        recorrido = tramos[0] / 2
    else:
        recorrido = max(tramos) + geo.inter.accesos[a].separador + min(tramos) / 2
    return redondear_arriba(max(par.verde_minimo_peatonal, recorrido / par.v_peaton))


def despeje_peatonal(geo: Geometria, a: str) -> int:
    """Tiempo para terminar el tramo más largo a la velocidad de despeje."""
    escala = longitud_cruce(geo, a) / geo.accesos[a].longitud_cebra
    largo = max(f - i for i, f in tramos_cebra(geo, a)) * escala
    return redondear_arriba(largo / geo.inter.parametros.v_peaton)


def detalles(geo: Geometria, puntos: list[PuntoConflicto]) -> list[DetalleEntretiempo]:
    """Entretiempo de cada punto de conflicto en los dos órdenes de paso."""
    salida = []
    for p in puntos:
        if p.tipo == "peatonal":
            salida += [_despeja_vehiculo_entra_peaton(geo, p), _despeja_peaton(geo, p)]
        else:
            salida.append(_vehiculos(geo, p.tray_a, p.tray_b, p.sa, p.sb, p.tipo))
            salida.append(_vehiculos(geo, p.tray_b, p.tray_a, p.sb, p.sa, p.tipo))
    return salida


def _despeje_vehicular(geo, tr, s0):
    """Devuelve (tü, velocidad, tr, amarillo) del vehículo que despeja."""
    par = geo.inter.parametros
    if tr.giro == DIRECTO:
        tu, v = par.sobrepaso_directo, par.v_despeje_directo
    else:
        tu = par.sobrepaso_giro
        v = par.v_despeje_giro_cerrado if tr.radio_interior < 10 else par.v_despeje_giro
    t_despeje = (s0 + par.longitud_vehiculo) / v
    return tu, v, t_despeje, amarillo(geo.inter.accesos[tr.acceso], par)


def _con_pisos(tu, tr, te, am) -> tuple[float, bool]:
    """Entretiempo con los dos pisos y si alguno de ellos fue el que rigió."""
    tz = max(max(tu + tr, am + 1) - te, am)
    return tz, tz > tu + tr - te + 1e-9


def _carril(tr) -> str:
    return f"{tr.acceso}{tr.carril + 1}"


def _vehiculos(geo, sale, entra, s0, se, tipo) -> DetalleEntretiempo:
    par = geo.inter.parametros
    tu, v, tr, am = _despeje_vehicular(geo, sale, s0)
    ve = par.v_entrada_vehiculo / 3.6
    te = se / ve
    tz, ajustado = _con_pisos(tu, tr, te, am)
    return DetalleEntretiempo(
        sale.codigo, entra.codigo, tipo, _carril(sale), _carril(entra), s0,
        par.longitud_vehiculo, v, tu, tr, se, ve, te, tz, ajustado,
    )


def _despeja_vehiculo_entra_peaton(geo, p) -> DetalleEntretiempo:
    par, t = geo.inter.parametros, p.tray_a
    ancho = geo.inter.accesos[_acceso_cebra(p)].cebra.ancho
    # El punto de conflicto es el centro de la cebra; si mide más de 4 m, 2 m antes del final.
    s0 = p.sa + max(0.0, ancho / 2 - 2.0)
    tu, v, tr, am = _despeje_vehicular(geo, t, s0)
    se = min(
        min(abs(p.franja[0] - i), abs(f - p.franja[1]))
        if i <= sum(p.franja) / 2 <= f
        else math.inf
        for i, f in _tramos_con_franja(geo, p)
    )
    te = 0.0 if se < 1.0 else se / par.v_entrada_peaton
    tz, ajustado = _con_pisos(tu, tr, te, am)
    return DetalleEntretiempo(
        p.a, p.b, "peatonal", _carril(t), "cebra", s0, par.longitud_vehiculo, v, tu, tr,
        se, par.v_entrada_peaton, te, tz, ajustado,
    )


def _despeja_peaton(geo, p) -> DetalleEntretiempo:
    par, a = geo.inter.parametros, _acceso_cebra(p)
    escala = longitud_cruce(geo, a) / geo.accesos[a].longitud_cebra
    s0 = escala * max(
        max(p.franja[1] - i, f - p.franja[0])
        for i, f in _tramos_con_franja(geo, p)
        if i <= sum(p.franja) / 2 <= f
    )
    se = max(0.0, p.sa - geo.inter.accesos[a].cebra.ancho / 2)
    ve = par.v_entrada_vehiculo / 3.6
    tr, te = s0 / par.v_peaton, se / ve
    return DetalleEntretiempo(
        p.b, p.a, "peatonal", "cebra", _carril(p.tray_a), s0, 0.0, par.v_peaton, 0.0, tr,
        se, ve, te, max(0.0, tr - te), False,
    )


def _acceso_cebra(p) -> str:
    return CODIGOS_PEATONALES[p.b]


def _tramos_con_franja(geo, p) -> list[tuple[float, float]]:
    """Tramos de la cebra; si la franja cae fuera de todos, se usa el cruce completo."""
    a = _acceso_cebra(p)
    tramos, medio = tramos_cebra(geo, a), sum(p.franja) / 2
    if any(i <= medio <= f for i, f in tramos):
        return tramos
    return [(0.0, geo.accesos[a].longitud_cebra)]


def matriz_de_entretiempos(grupos: list[Grupo], lista: list[DetalleEntretiempo]) -> np.ndarray:
    """Entretiempo entero que rige cuando la fila despeja y la columna entra (NaN: no hay)."""
    de = {c: i for i, g in enumerate(grupos) for c in g.codigos}
    m = np.full((len(grupos), len(grupos)), np.nan)
    for d in lista:
        i, j = de[d.despeja], de[d.entra]
        m[i, j] = np.nanmax([m[i, j], d.tz_redondeado])
    return m


def detalle_que_rige(
    grupos: list[Grupo], lista: list[DetalleEntretiempo]
) -> list[tuple[int, int, DetalleEntretiempo]]:
    """El cálculo más desfavorable de cada par de grupos."""
    de = {c: i for i, g in enumerate(grupos) for c in g.codigos}
    peor: dict[tuple[int, int], DetalleEntretiempo] = {}
    for d in lista:
        k = de[d.despeja], de[d.entra]
        if k not in peor or d.tz > peor[k].tz:
            peor[k] = d
    return [(i, j, d) for (i, j), d in sorted(peor.items(), key=lambda x: x[0])]
