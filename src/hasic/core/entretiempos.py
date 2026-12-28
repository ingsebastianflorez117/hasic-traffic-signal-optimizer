"""Tiempos de seguridad: Manual de Señalización Vial 2024, 4.4.4, y RILSA, 2.5.

    tz = tü + tr - te        (en el Manual, Ti = Tp + (Dd + Lv) / Vd - De / Ve)

con tü el tiempo de paso, tr el de despeje y te el de entrada del que arranca.
El Manual define el tiempo de seguridad como el amarillo más un periodo de todo rojo. Por eso,
cuando despeja un vehículo, tz no baja de amarillo + 1 s (criterio HASIC). Ese piso cubre
también el de RILSA 2.5.2, tü + tr >= amarillo + 1.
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
VEHICULO, BICICLETA, PEATON = "vehículo", "bicicleta", "peatón"
TODO_ROJO_MINIMO = 1  # s


@dataclass
class DetalleEntretiempo:
    """Cálculo del entretiempo para un punto de conflicto y un orden de paso."""

    despeja: str
    entra: str
    tipo: str
    usuario: str  # quién despeja: vehículo, bicicleta o peatón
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
    ajustado: bool  # rige el piso de amarillo más todo rojo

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
    """Manual 4.6.8.4: 7 s. RILSA 2.7.4: al menos la mitad del cruce.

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
    """Tiempo de paso más el de cruzar el tramo más largo a la velocidad de despeje."""
    escala = longitud_cruce(geo, a) / geo.accesos[a].longitud_cebra
    largo = max(f - i for i, f in tramos_cebra(geo, a)) * escala
    par = geo.inter.parametros
    return redondear_arriba(par.sobrepaso_peaton + largo / par.v_peaton)


def detalles(geo: Geometria, puntos: list[PuntoConflicto]) -> list[DetalleEntretiempo]:
    """Entretiempo de cada punto de conflicto en los dos órdenes de paso."""
    salida = []
    for p in puntos:
        if p.tipo == "peatonal":
            for usuario in _usuarios(geo, p.tray_a):
                salida.append(_despeja_vehiculo_entra_peaton(geo, p, usuario))
            salida.append(_despeja_peaton(geo, p))
        else:
            for sale, entra, s0, se in (
                (p.tray_a, p.tray_b, p.sa, p.sb), (p.tray_b, p.tray_a, p.sb, p.sa)
            ):
                for usuario in _usuarios(geo, sale):
                    salida.append(_vehiculos(geo, sale, entra, s0, se, p.tipo, usuario))
    return salida


def _usuarios(geo, tr) -> list[str]:
    """Usuarios que despejan por separado: el Manual pide un cálculo para cada uno."""
    vol = geo.inter.accesos[tr.acceso].volumenes.get(tr.giro)
    con_bicicletas = geo.inter.parametros.despeje_bicicletas and vol and vol.bicicletas > 0
    return [VEHICULO, BICICLETA] if con_bicicletas else [VEHICULO]


def _despeje(geo, tr, s0, usuario):
    """Devuelve (tü, velocidad, longitud, tr) de quien despeja, vehículo o bicicleta."""
    par = geo.inter.parametros
    if usuario == BICICLETA:
        tu, v, largo = par.sobrepaso_bicicleta, par.v_despeje_bicicleta, 0.0
    elif tr.giro == DIRECTO:
        tu, v, largo = par.sobrepaso_directo, par.v_despeje_directo, par.longitud_vehiculo
    else:
        cerrado = tr.radio_interior < 10
        v = par.v_despeje_giro_cerrado if cerrado else par.v_despeje_giro
        tu, largo = par.sobrepaso_giro, par.longitud_vehiculo
    return tu, v, largo, (s0 + largo) / v


def _con_piso(tu, tr, te, am) -> tuple[float, bool]:
    """Entretiempo de quien ve amarillo, y si rige el piso de amarillo más todo rojo."""
    tz, piso = tu + tr - te, am + TODO_ROJO_MINIMO
    return max(tz, piso), piso > tz + 1e-9


def _carril(tr) -> str:
    return f"{tr.acceso}{tr.carril + 1}"


def _vehiculos(geo, sale, entra, s0, se, tipo, usuario) -> DetalleEntretiempo:
    par = geo.inter.parametros
    tu, v, largo, tr = _despeje(geo, sale, s0, usuario)
    ve = par.v_entrada_vehiculo / 3.6
    te = se / ve
    tz, ajustado = _con_piso(tu, tr, te, amarillo(geo.inter.accesos[sale.acceso], par))
    return DetalleEntretiempo(
        sale.codigo, entra.codigo, tipo, usuario, _carril(sale), _carril(entra), s0,
        largo, v, tu, tr, se, ve, te, tz, ajustado,
    )


def _despeja_vehiculo_entra_peaton(geo, p, usuario) -> DetalleEntretiempo:
    """El peatón puede estar ya en el borde, así que su tiempo de entrada es cero."""
    par, t = geo.inter.parametros, p.tray_a
    ancho = geo.inter.accesos[_acceso_cebra(p)].cebra.ancho
    # El punto de conflicto es el centro de la cebra; si mide más de 4 m, 2 m antes del final.
    s0 = p.sa + max(0.0, ancho / 2 - 2.0)
    tu, v, largo, tr = _despeje(geo, t, s0, usuario)
    tz, ajustado = _con_piso(tu, tr, 0.0, amarillo(geo.inter.accesos[t.acceso], par))
    return DetalleEntretiempo(
        p.a, p.b, "peatonal", usuario, _carril(t), "cebra", s0, largo, v, tu, tr,
        0.0, 0.0, 0.0, tz, ajustado,
    )


def _despeja_peaton(geo, p) -> DetalleEntretiempo:
    """El peatón recorre toda la calzada o, con refugio, el tramo donde está el conflicto."""
    par, a = geo.inter.parametros, _acceso_cebra(p)
    escala = longitud_cruce(geo, a) / geo.accesos[a].longitud_cebra
    s0 = escala * max(
        f - i for i, f in _tramos_con_franja(geo, p) if i <= sum(p.franja) / 2 <= f
    )
    se = max(0.0, p.sa - geo.inter.accesos[a].cebra.ancho / 2)
    ve = par.v_entrada_vehiculo / 3.6
    tu, tr, te = par.sobrepaso_peaton, s0 / par.v_peaton, se / ve
    return DetalleEntretiempo(
        p.b, p.a, "peatonal", PEATON, "cebra", _carril(p.tray_a), s0, 0.0, par.v_peaton, tu, tr,
        se, ve, te, max(0.0, tu + tr - te), False,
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
        if k not in peor or d.tz > peor[k].tz + 1e-9:
            peor[k] = d
    return [(i, j, d) for (i, j), d in sorted(peor.items(), key=lambda x: x[0])]
