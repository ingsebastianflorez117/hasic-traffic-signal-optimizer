"""Punto de entrada del cálculo: de una Interseccion a un Resultado completo."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .conflictos import (
    INCOMPATIBLE,
    Grupo,
    PuntoConflicto,
    formar_grupos,
    matriz_de_conflictos,
    puntos_de_conflicto,
)
from .demanda import CarrilCargado, carga_de_salida, cargar_carriles
from .desempeno import (
    DesempenoCarril,
    demora_media,
    evaluar,
    nivel_de_servicio,
    saturacion_critica,
)
from .entretiempos import (
    DetalleEntretiempo,
    amarillo,
    detalle_que_rige,
    detalles,
    matriz_de_entretiempos,
    verde_minimo_peatonal,
)
from .fases import Datos, Fase, Plan, alternativas, plan_manual, verificar
from .geometria import Geometria
from .modelo import ErrorDeDatos, Interseccion
from .normativa import Hallazgo, Normativa, diagnosticar_geometria, diagnosticar_plan


@dataclass
class PlanEvaluado:
    plan: Plan
    desempeno: list[DesempenoCarril]
    fallas: list[str]
    hallazgos: list[Hallazgo]

    @property
    def demora(self) -> float:
        return demora_media(self.desempeno)

    @property
    def saturacion(self) -> float:
        return saturacion_critica(self.desempeno)

    @property
    def sin_semaforos(self) -> bool:
        """Glorieta donde todas las entradas ceden el paso: no hay ciclo ni fases."""
        return not self.plan.fases

    @property
    def nivel(self) -> str:
        return nivel_de_servicio(self.demora, self.saturacion, self.sin_semaforos)


@dataclass
class Resultado:
    inter: Interseccion
    geo: Geometria
    grupos: list[Grupo]
    puntos: list[PuntoConflicto]
    conflictos: np.ndarray
    detalles: list[DetalleEntretiempo]
    entretiempos: np.ndarray
    carriles: list[CarrilCargado]
    datos: Datos
    geometria: list[Hallazgo]
    planes: list[PlanEvaluado] = field(default_factory=list)
    existente: PlanEvaluado | None = None
    error_existente: str = ""  # por qué no se pudo evaluar el plan existente

    @property
    def optimo(self) -> PlanEvaluado | None:
        return self.planes[0] if self.planes else None

    def detalle_que_rige(self):
        return detalle_que_rige(self.grupos, self.detalles)

    def nombres(self, indices) -> str:
        return ", ".join(self.grupos[i].nombre for i in indices)


def calcular(inter: Interseccion, normativa: Normativa | None = None) -> Resultado:
    inter.validar()
    norma = normativa or Normativa()
    par = inter.parametros
    geo = Geometria(inter)
    puntos = puntos_de_conflicto(geo)
    grupos = formar_grupos(geo)
    conflictos = matriz_de_conflictos(geo, grupos, puntos)
    lista = detalles(geo, puntos)
    tz = matriz_de_entretiempos(grupos, lista)
    carriles = cargar_carriles(geo, grupos, puntos)

    carga = np.zeros(len(grupos))
    for c in carriles:
        if not grupos[c.grupo].semaforo:
            continue  # no necesita verde
        carga[c.grupo] = max(carga[c.grupo], c.carga)
    for i, g in enumerate(grupos):
        if g.salida:
            carga[i] = carga_de_salida(geo, g.acceso)
    verde_min = np.array([
        0 if not g.semaforo else verde_minimo_peatonal(geo, g.acceso, g.codigos[0]) if g.peatonal else par.verde_minimo_vehicular
        for g in grupos
    ], dtype=float)
    amar = np.array([
        0 if g.peatonal or not g.semaforo else amarillo(inter.accesos[g.acceso], par) for g in grupos
    ], dtype=float)
    datos = Datos(grupos, _dos_tiempos(grupos, conflictos) if inter.solo_cebras else conflictos, tz, carga, verde_min, amar, par, geo.anillo is not None,
                  geo.anillo is not None and inter.glorieta.senda_bici)

    largos = {(a, i): min(c.largo or acc.largo, acc.largo) for a, acc in inter.accesos.items()
              for i, c in enumerate(acc.carriles)} if inter.complejo else None

    con_semaforos = not (geo.anillo and all(map(inter.sin_semaforo, geo.accesos)))

    def evaluado(plan: Plan) -> PlanEvaluado:
        desempeno = evaluar(plan, carriles, par)
        fallas = verificar(datos, plan) if plan.fases else []
        return PlanEvaluado(
            plan, desempeno, fallas,
            diagnosticar_plan(plan, datos, desempeno, norma, fallas, largos),
        )

    planes = (alternativas(datos, lambda p: demora_media(evaluar(p, carriles, par)))
              if con_semaforos else [Plan([], 0.0, {})])
    resultado = Resultado(
        inter, geo, grupos, puntos, conflictos, lista, tz, carriles, datos,
        diagnosticar_geometria(geo, puntos, norma), [evaluado(p) for p in planes],
    )
    if inter.plan_existente:
        try:
            resultado.existente = evaluado(plan_manual(datos, _fases_manuales(inter, grupos)))
        except ErrorDeDatos as e:  # no impide calcular el plan nuevo
            resultado.error_existente = str(e)
    return resultado


def _dos_tiempos(grupos: list[Grupo], conflictos: np.ndarray) -> np.ndarray:
    """Conflictos con los que se buscan las fases de una glorieta que solo tiene semáforos en las cebras.

    Cada cebra es independiente de las demás. Se coordinan en dos tiempos, todos los peatones y todos los
    vehículos, para no probar las miles de combinaciones equivalentes.
    """
    m = np.zeros_like(conflictos)
    for i, a in enumerate(grupos):
        for j, b in enumerate(grupos):
            if a.peatonal != b.peatonal and a.semaforo and b.semaforo:
                m[i, j] = INCOMPATIBLE
    return m


def _fases_manuales(inter: Interseccion, grupos: list[Grupo]) -> list[Fase]:
    de = {c: i for i, g in enumerate(grupos) for c in g.codigos}
    fases = []
    for k, f in enumerate(inter.plan_existente, 1):
        desconocidos = [m for m in f.movimientos if m not in de]
        if desconocidos:
            raise ErrorDeDatos(
                f"Plan existente, fase {k}: no existen los movimientos {', '.join(desconocidos)}."
            )
        if f.verde <= 0 or f.amarillo < 0 or f.todo_rojo < 0:
            raise ErrorDeDatos(f"Plan existente, fase {k}: los tiempos no son válidos.")
        activos = sorted({de[m] for m in f.movimientos})
        for g in activos:
            faltan = set(grupos[g].codigos) - set(f.movimientos)
            if faltan:
                raise ErrorDeDatos(
                    f"Plan existente, fase {k}: {', '.join(sorted(faltan))} comparte carril con "
                    f"otro movimiento de la fase y debe incluirse."
                )
        fases.append(Fase(activos, f.verde, f.amarillo, f.todo_rojo))
    return fases
