"""Demanda en automóviles directos equivalentes (ADE) y flujo de saturación por carril."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .codificacion import DIRECTO, GIRO_U, IZQUIERDA, codigo
from .conflictos import PERMITIDO, Grupo, PuntoConflicto, clasificar
from .geometria import Geometria
from .modelo import TIPOS_VEHICULO, Parametros, Volumen

PASOS_REPARTO = 200


@dataclass
class CarrilCargado:
    acceso: str
    indice: int
    grupo: int
    flujos: dict[str, float] = field(default_factory=dict)  # ADE/h por movimiento
    saturacion: float = 0.0  # ADE por hora de verde

    @property
    def flujo(self) -> float:
        return sum(self.flujos.values())

    @property
    def carga(self) -> float:
        """Factor de carga y = q / s."""
        return self.flujo / self.saturacion


def flujo_equivalente(v: Volumen, par: Parametros) -> float:
    """Volumen en ADE/h llevado al cuarto de hora de máxima demanda: q = Σ(V·E) / FHP."""
    return sum(getattr(v, t) * getattr(par, f"eq_{t}") for t in TIPOS_VEHICULO) / v.fhp


def saturacion_carril(par: Parametros, pendiente: float, giros) -> float:
    """s = s0 · f_sitio · (1 - 0.03·i) / (1 + 1.53·Σ(p/r)).

    `giros` son pares (proporción del flujo del carril, radio de giro). Con un carril
    exclusivo de giro (p = 1) queda la expresión de Webster s = s0 / (1 + 1.53/r).
    """
    friccion = sum(p / max(r, 1.0) for p, r in giros if math.isfinite(r))
    return (
        par.saturacion_base * par.factor_sitio * (1 - 0.03 * pendiente) / (1 + 1.53 * friccion)
    )


def cargar_carriles(
    geo: Geometria, grupos: list[Grupo], puntos: list[PuntoConflicto]
) -> list[CarrilCargado]:
    """Reparte la demanda entre los carriles de cada acceso igualando el factor de carga."""
    par = geo.inter.parametros
    de = {c: i for i, g in enumerate(grupos) for c in g.codigos}
    radio = {
        (t.acceso, t.carril, t.giro): t.radio_interior + t.ancho / 2 for t in geo.trayectorias
    }
    permisivos = {
        c
        for p in puntos
        if p.tipo != "peatonal" and clasificar(geo, p) == PERMITIDO
        for c, t in ((p.a, p.tray_a), (p.b, p.tray_b))
        if t.giro in (IZQUIERDA, GIRO_U)
    }

    def saturacion(c: CarrilCargado) -> float:
        acc, total = geo.inter.accesos[c.acceso], c.flujo
        giros = [
            (
                c.flujos[codigo(c.acceso, g)] / total if total else 1 / len(c.flujos),
                radio.get((c.acceso, c.indice, g), math.inf),
            )
            for g in acc.carriles[c.indice].giros
            if g != DIRECTO
        ]
        return saturacion_carril(par, acc.pendiente, giros)

    resultado = []
    for a in geo.accesos:
        acc = geo.inter.accesos[a]
        carriles = [
            CarrilCargado(a, i, de[codigo(a, c.giros[0])], {codigo(a, g): 0.0 for g in c.giros})
            for i, c in enumerate(acc.carriles)
        ]

        demanda = {}
        for g in acc.giros_habilitados():
            cod = codigo(a, g)
            q = flujo_equivalente(acc.volumenes.get(g, Volumen()), par)
            demanda[cod] = q * (par.eq_izquierda_opuesta if cod in permisivos else 1.0)
        opciones = {cod: [c for c in carriles if cod in c.flujos] for cod in demanda}
        # Primero los movimientos con menos carriles donde escoger.
        for cod in sorted(demanda, key=lambda m: (len(opciones[m]), m)):
            pasos = PASOS_REPARTO if len(opciones[cod]) > 1 else 1
            for _ in range(pasos):
                mejor = min(opciones[cod], key=lambda c: c.flujo / saturacion(c))
                mejor.flujos[cod] += demanda[cod] / pasos
        for c in carriles:
            c.saturacion = saturacion(c)
        resultado += carriles
    return resultado
