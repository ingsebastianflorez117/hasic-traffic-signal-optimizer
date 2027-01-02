"""Capacidad, grado de saturación, demora, nivel de servicio y cola."""

from __future__ import annotations

import math
from dataclasses import dataclass

from . import ingenieria as it
from .demanda import CarrilCargado
from .fases import Plan
from .modelo import Parametros

PERIODO = 0.25  # h de análisis
ESPACIO_VEHICULO = 6.0  # m por automóvil equivalente en cola
LIMITES_NIVEL = ((10, "A"), (20, "B"), (35, "C"), (55, "D"), (80, "E"))
LIMITES_CEDIENDO = ((10, "A"), (15, "B"), (25, "C"), (35, "D"), (50, "E"))  # entradas sin semáforo


@dataclass
class DesempenoCarril:
    carril: CarrilCargado
    verde_efectivo: float
    capacidad: float
    saturacion: float  # x = q / c
    demora: float  # s por vehículo
    cola: float  # m al terminar el rojo; si cede el paso, la del percentil 95
    d1: float = 0.0  # demora uniforme: la espera por el rojo
    d2: float = 0.0  # demora incremental: llegadas al azar y sobresaturación
    d3: float = 0.0  # demora por la cola que ya había al empezar el periodo
    pf: float = 1.0  # factor de coordinación, ya incluido en d1

    @property
    def nivel(self) -> str:
        return nivel_de_servicio(self.demora, self.saturacion, self.carril.cede)


def nivel_de_servicio(demora: float, x: float = 0.0, cede: bool = False) -> str:
    """Criterio del HCM por demora, con semáforo o cediendo el paso; con x > 1 el nivel es F."""
    if x > 1:
        return "F"
    return next((n for lim, n in (LIMITES_CEDIENDO if cede else LIMITES_NIVEL) if demora <= lim), "F")


def demora_hcm(ciclo: float, verde: float, capacidad: float, x: float) -> float:
    """Demora uniforme más incremental del HCM 2000, con llegadas aleatorias."""
    return sum(partes_demora(ciclo, verde, capacidad, x))


def partes_demora(ciclo: float, verde: float, capacidad: float, x: float, filtro: float = 1.0) -> tuple[float, float]:
    """`filtro` es I, el efecto de la intersección anterior sobre las llegadas (1: aislada)."""
    lam = verde / ciclo
    d1 = 0.5 * ciclo * (1 - lam) ** 2 / (1 - min(1.0, x) * lam) if lam < 1 else 0.0
    a = x - 1
    d2 = 900 * PERIODO * (a + math.sqrt(a * a + 4 * filtro * x / (capacidad * PERIODO)))
    return d1, d2


def partes_demora_cediendo(capacidad: float, x: float) -> tuple[float, float]:
    """Demora de control de una entrada de glorieta sin semáforo (NCHRP 672 y HCM 2010).

    d = 3600/c + 5·mín(x; 1) + 900·T·[(x - 1) + raíz((x - 1)² + (3600/c)·x / (450·T))]. La primera parte es
    atender al primer vehículo y detenerse; la segunda, la espera en la cola.
    """
    servicio = 3600 / capacidad
    a = x - 1
    return (servicio + 5 * min(x, 1.0),
            900 * PERIODO * (a + math.sqrt(a * a + servicio * x / (450 * PERIODO))))


def cola_cediendo(capacidad: float, x: float) -> float:
    """Cola del percentil 95, en vehículos (NCHRP 672 y HCM 2010)."""
    a = x - 1
    return 900 * PERIODO * (a + math.sqrt(a * a + 3600 / capacidad * x / (150 * PERIODO))) * capacidad / 3600


def evaluar(plan: Plan, carriles: list[CarrilCargado], par: Parametros) -> list[DesempenoCarril]:
    salida = []
    for c in carriles:
        if c.cede:
            x = c.flujo / c.saturacion
            d1, d2 = partes_demora_cediendo(c.saturacion, x) if c.flujo else (0.0, 0.0)
            cola = cola_cediendo(c.saturacion, x) if c.flujo else 0.0
            salida.append(DesempenoCarril(c, 0.0, c.saturacion, x, d1 + d2, cola * ESPACIO_VEHICULO, d1, d2))
            continue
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
        cola = c.cola_inicial + c.flujo * rojo / 3600 + max(0.0, c.flujo - cap) * PERIODO
        d1 = d2 = d3 = 0.0
        pf = it.factor_coordinacion(c.llegada, efectivo / plan.ciclo)
        if c.flujo:
            d1, d2 = partes_demora(plan.ciclo, efectivo, cap, x, it.factor_aguas_arriba(c.aguas_arriba))
            d1 *= pf
            d3 = it.demora_por_cola_inicial(c.cola_inicial, cap, x, PERIODO)
        salida.append(DesempenoCarril(
            c, efectivo, cap, x, d1 + d2 + d3, cola * ESPACIO_VEHICULO, d1, d2, d3, pf))
    return salida


def demora_media(resultados: list[DesempenoCarril]) -> float:
    """Demora ponderada por el flujo de cada carril."""
    con_flujo = [r for r in resultados if r.carril.flujo > 0]
    total = sum(r.carril.flujo for r in con_flujo)
    return sum(r.demora * r.carril.flujo for r in con_flujo) / total if total else 0.0


def saturacion_critica(resultados: list[DesempenoCarril]) -> float:
    return max((r.saturacion for r in resultados if r.carril.flujo > 0), default=0.0)
