"""Capacidad, grado de saturación, demora, nivel de servicio y cola."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .demanda import CarrilCargado
from .fases import Plan
from .modelo import Parametros

PERIODO = 0.25  # h de análisis
ESPACIO_VEHICULO = 6.0  # m por automóvil equivalente en cola
LIMITES_NIVEL = ((10, "A"), (20, "B"), (35, "C"), (55, "D"), (80, "E"))


@dataclass
class DesempenoCarril:
    carril: CarrilCargado
    verde_efectivo: float
    capacidad: float
    saturacion: float  # x = q / c
    demora: float  # s por vehículo
    cola: float  # m al terminar el rojo
    d1: float = 0.0  # demora uniforme: la espera por el rojo
    d2: float = 0.0  # demora incremental: llegadas al azar y sobresaturación

    @property
    def nivel(self) -> str:
        return nivel_de_servicio(self.demora, self.saturacion)


def nivel_de_servicio(demora: float, x: float = 0.0) -> str:
    """Criterio HCM 2000 por demora; con x > 1 el nivel es F."""
    if x > 1:
        return "F"
    return next((n for lim, n in LIMITES_NIVEL if demora <= lim), "F")


def demora_hcm(ciclo: float, verde: float, capacidad: float, x: float) -> float:
    """Demora uniforme más incremental del HCM 2000, con llegadas aleatorias."""
    return sum(partes_demora(ciclo, verde, capacidad, x))


def partes_demora(ciclo: float, verde: float, capacidad: float, x: float) -> tuple[float, float]:
    lam = verde / ciclo
    d1 = 0.5 * ciclo * (1 - lam) ** 2 / (1 - min(1.0, x) * lam) if lam < 1 else 0.0
    a = x - 1
    d2 = 900 * PERIODO * (a + math.sqrt(a * a + 4 * x / (capacidad * PERIODO)))
    return d1, d2


def evaluar(plan: Plan, carriles: list[CarrilCargado], par: Parametros) -> list[DesempenoCarril]:
    salida = []
    for c in carriles:
        verde = plan.ventanas.get(c.grupo, (0.0, 0.0))[1]
        if verde >= plan.ciclo:
            efectivo = plan.ciclo
        else:
            efectivo = max(0.0, verde - par.perdida_arranque + par.ganancia_amarillo)
        if efectivo <= 0:
            salida.append(DesempenoCarril(c, 0.0, 0.0, math.inf, math.inf, math.inf))
            continue
        cap = c.saturacion * efectivo / plan.ciclo
        x = c.flujo / cap
        rojo = plan.ciclo - efectivo
        # Cola que se forma en rojo más el excedente si la demanda supera la capacidad
        cola = c.flujo * rojo / 3600 + max(0.0, c.flujo - cap) * PERIODO
        d1, d2 = partes_demora(plan.ciclo, efectivo, cap, x) if c.flujo else (0.0, 0.0)
        salida.append(DesempenoCarril(c, efectivo, cap, x, d1 + d2, cola * ESPACIO_VEHICULO, d1, d2))
    return salida


def demora_media(resultados: list[DesempenoCarril]) -> float:
    """Demora ponderada por el flujo de cada carril."""
    con_flujo = [r for r in resultados if r.carril.flujo > 0]
    total = sum(r.carril.flujo for r in con_flujo)
    return sum(r.demora * r.carril.flujo for r in con_flujo) / total if total else 0.0


def saturacion_critica(resultados: list[DesempenoCarril]) -> float:
    return max((r.saturacion for r in resultados if r.carril.flujo > 0), default=0.0)
