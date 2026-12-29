"""Demanda en automóviles directos equivalentes (ADE) y flujo de saturación por carril."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .codificacion import (
    BICI,
    BRT,
    DIRECTO,
    GIRO_U,
    IZQUIERDA,
    MIXTO,
    TIPOS_CARRIL,
    clase_giro,
    codigo_flujo,
)
from .conflictos import PERMITIDO, Grupo, PuntoConflicto, clasificar, indice_de_grupos
from .geometria import Geometria
from .glorieta import capacidad_cediendo
from .modelo import TIPOS_VEHICULO, Interseccion, Parametros, Volumen

PASOS_REPARTO = 200


@dataclass
class CarrilCargado:
    acceso: str
    indice: int
    grupo: int
    flujos: dict[str, float] = field(default_factory=dict)  # ADE/h por movimiento
    saturacion: float = 0.0  # ADE por hora de verde (bicicletas en un carril bici)
    tipo: str = MIXTO

    @property
    def flujo(self) -> float:
        return sum(self.flujos.values())

    @property
    def carga(self) -> float:
        """Factor de carga y = q / s."""
        return self.flujo / self.saturacion


@dataclass
class Demanda:
    """Volumen de un movimiento y el tipo de carril por el que circula."""

    acceso: str
    giro: str
    origen: str  # a qué usuario corresponde el volumen: "mixed", "brt" o "bici"
    carril: str | None  # tipo de carril que lo atiende; None si ninguno permite el movimiento
    volumen: Volumen


def asignar_demanda(inter: Interseccion) -> list[Demanda]:
    """Lleva cada volumen a su tipo de carril o, si no existe, a los carriles mixtos."""
    lista = []
    for a, acc in inter.accesos.items():
        for origen in TIPOS_CARRIL:
            for g, v in acc.volumenes_de(origen).items():
                carril = next((t for t in (origen, MIXTO) if g in acc.giros_habilitados(t)), None)
                lista.append(Demanda(a, g, origen, carril, v))
    return lista


def flujo_de_demanda(d: Demanda, par: Parametros) -> float:
    """Flujo en las unidades del carril: bicicletas/h en el carril bici y ADE/h en los demás."""
    if d.carril == BICI:
        return d.volumen.bicicletas / d.volumen.fhp
    if d.origen == BRT:
        return d.volumen.buses * par.eq_brt / d.volumen.fhp
    return flujo_equivalente(d.volumen, par)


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
    de = indice_de_grupos(grupos)
    radio = {
        (t.acceso, t.carril, t.giro): t.radio_interior + t.ancho / 2 for t in geo.trayectorias
    }
    permisivos = {
        c
        for p in puntos
        if not geo.anillo and p.tipo != "peatonal" and clasificar(geo, p) == PERMITIDO
        for c, t in ((p.a, p.tray_a), (p.b, p.tray_b))
        if t.clase in (IZQUIERDA, GIRO_U)
    }

    asignadas = asignar_demanda(geo.inter)
    cediendo = {}  # capacidad de las entradas de una glorieta que no tienen semáforo
    for a in filter(geo.inter.sin_semaforo, geo.accesos):
        flujos: dict[tuple[str, str, str], float] = {}
        for d in asignadas:
            if d.carril:
                k = d.acceso, d.giro, d.carril
                flujos[k] = flujos.get(k, 0.0) + flujo_de_demanda(d, par)
        cediendo[a] = capacidad_cediendo(geo.anillo.circulante(a, flujos))

    def saturacion(c: CarrilCargado) -> float:
        acc, total = geo.inter.accesos[c.acceso], c.flujo
        if c.acceso in cediendo:
            return cediendo[c.acceso]
        if c.tipo == BICI:
            return par.saturacion_bici
        giros = [
            (
                c.flujos[codigo_flujo(c.acceso, g, c.tipo)] / total if total else 1 / len(c.flujos),
                radio.get((c.acceso, c.indice, g), math.inf),
            )
            for g in acc.carriles[c.indice].giros
            if geo.anillo or clase_giro(c.acceso, g) != DIRECTO
        ]
        return saturacion_carril(par, acc.pendiente, giros)

    resultado = []
    for a in geo.accesos:
        acc = geo.inter.accesos[a]
        carriles = [
            CarrilCargado(a, i, de[f"{a}{i + 1}"],
                          {codigo_flujo(a, g, c.tipo): 0.0 for g in c.giros}, tipo=c.tipo)
            for i, c in enumerate(acc.carriles)
        ]

        demanda = {}
        for c in acc.carriles:
            demanda |= {codigo_flujo(a, g, c.tipo): 0.0 for g in c.giros}
        for d in asignadas:
            if d.acceso == a and d.carril:
                cod = codigo_flujo(a, d.giro, d.carril)
                factor = par.eq_izquierda_opuesta if cod in permisivos else 1.0
                demanda[cod] += flujo_de_demanda(d, par) * factor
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
