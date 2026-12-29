"""Búsqueda de fases, cálculo de ciclo y verdes, y verificación del plan."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from itertools import permutations

import numpy as np

from .conflictos import COMPATIBLE, INCOMPATIBLE, PERMITIDO, Grupo
from .modelo import Parametros

MAX_CONJUNTOS = 4000  # conjuntos de fases que se generan
MAX_EVALUADOS = 150  # conjuntos, los más prometedores, que se programan en detalle
MAX_ORDENES = 18000  # órdenes de fases que se prueban; solo limita los planes de más de 6 fases


@dataclass
class Datos:
    """Lo que necesita la programación de tiempos, ya calculado por grupo."""

    grupos: list[Grupo]
    conflictos: np.ndarray
    entretiempos: np.ndarray
    carga: np.ndarray  # factor de carga y de cada grupo (0 en peatones)
    verde_min: np.ndarray
    amarillo: np.ndarray  # 0 en peatones
    par: Parametros
    glorieta: bool = False
    senda: bool = False  # las bicicletas rodean la glorieta por su propia senda


@dataclass
class Fase:
    grupos: list[int]
    verde: float
    amarillo: float
    todo_rojo: float
    carga: float = 0.0  # y crítico de la fase
    verde_min: float = 0.0

    @property
    def entretiempo(self) -> float:
        return self.amarillo + self.todo_rojo


@dataclass
class Plan:
    fases: list[Fase]
    ciclo: float
    ventanas: dict[int, tuple[float, float]]  # verde de cada grupo: (inicio, duración)
    carga_total: float = 0.0  # Y
    tiempo_perdido: float = 0.0  # L
    ciclo_teorico: float = math.inf  # antes de aplicar límites y redondeo
    ciclo_requerido: float = math.inf  # RILSA, con la saturación objetivo
    problemas: list[str] = field(default_factory=list)

    def inicio_fase(self, k: int) -> float:
        return sum(f.verde + f.entretiempo for f in self.fases[:k])


# --- fórmulas ---------------------------------------------------------------------
def ciclo_webster(perdido: float, carga: float) -> float:
    """C0 = (1.5·L + 5) / (1 - Y)."""
    return (1.5 * perdido + 5) / (1 - carga) if carga < 1 else math.inf


def ciclo_rilsa(perdido: float, cargas, minimos, saturacion: float) -> float:
    """Ciclo requerido, RILSA 2.6.

    Las fases cuyo verde mínimo supera al que pide su demanda pasan al numerador:
    C = (L + Σ v_mín) / (1 - Σ y/x).
    """
    fijas: set[int] = set()
    while True:
        libres = sum(y / saturacion for k, y in enumerate(cargas) if k not in fijas)
        if libres >= 1:
            return math.inf
        c = (perdido + sum(minimos[k] for k in fijas)) / (1 - libres)
        nuevas = {
            k
            for k, y in enumerate(cargas)
            if k not in fijas and y / saturacion * c < minimos[k] - 1e-9
        }
        if not nuevas:
            return c
        fijas |= nuevas


def repartir_verde(disponible: float, cargas, minimos) -> list[float]:
    """Reparto proporcional a la carga, g = y/Y·(C - L), sin bajar de los mínimos."""
    n = len(cargas)
    verdes = [float(m) for m in minimos]
    if disponible <= sum(minimos):
        return verdes
    libres = set(range(n))
    while libres:
        resto = disponible - sum(verdes[k] for k in range(n) if k not in libres)
        total = sum(cargas[k] for k in libres)
        prueba = {
            k: resto * (cargas[k] / total if total > 0 else 1 / len(libres)) for k in libres
        }
        cortas = {k for k in libres if prueba[k] < minimos[k] - 1e-9}
        if not cortas:
            for k, v in prueba.items():
                verdes[k] = v
            break
        libres -= cortas
    return verdes


def _a_enteros(valores: list[float], minimos) -> list[int]:
    """Redondea conservando la suma y respetando los mínimos."""
    total = round(sum(valores))
    enteros = [max(math.floor(v + 1e-9), math.ceil(m - 1e-9)) for v, m in zip(valores, minimos)]
    orden = sorted(range(len(valores)), key=lambda k: enteros[k] - valores[k])
    for i in range(max(0, total - sum(enteros))):
        enteros[orden[i % len(orden)]] += 1
    return enteros


# --- búsqueda de fases ----------------------------------------------------------------
def cliques_maximales(conflictos: np.ndarray) -> list[frozenset[int]]:
    """Conjuntos máximos de grupos que pueden tener verde a la vez (Bron-Kerbosch)."""
    n = len(conflictos)
    vecinos = [
        {j for j in range(n) if j != i and conflictos[i, j] != INCOMPATIBLE} for i in range(n)
    ]
    salida = []

    def expandir(r, p, x):
        if not p and not x:
            salida.append(frozenset(r))
            return
        pivote = max(p | x, key=lambda v: len(vecinos[v] & p))
        for v in sorted(p - vecinos[pivote]):
            expandir(r | {v}, p & vecinos[v], x & vecinos[v])
            p, x = p - {v}, x | {v}

    expandir(set(), set(range(n)), set())
    return salida


def conjuntos_de_fases(cliques, n: int, maximo: int) -> list[tuple[frozenset[int], ...]]:
    """Combinaciones sin fases sobrantes que dan verde a todos los grupos."""
    vistos, salida = set(), []

    def buscar(elegidas, faltan):
        if len(salida) >= MAX_CONJUNTOS:
            return
        if not faltan:
            clave = frozenset(elegidas)
            sobra = any(
                frozenset().union(*(c for c in elegidas if c is not e)) >= todos for e in elegidas
            )
            if clave not in vistos and (not sobra or len(elegidas) == 1):
                vistos.add(clave)
                salida.append(tuple(elegidas))
            return
        if len(elegidas) == maximo:
            return
        g = min(faltan, key=lambda i: sum(i in c for c in cliques))
        for c in cliques:
            if g in c:
                buscar(elegidas + [c], faltan - c)

    todos = frozenset(range(n))
    buscar([], todos)
    return salida


def _tramo_continuo(activa: list[bool]) -> list[int]:
    """Tramo cíclico más largo de fases seguidas en las que un grupo puede tener verde."""
    p = len(activa)
    if all(activa):
        return list(range(p))
    mejor: list[int] = []
    for i in range(p):
        if activa[i] and not activa[i - 1]:
            tramo = [i]
            while activa[(tramo[-1] + 1) % p]:
                tramo.append((tramo[-1] + 1) % p)
            if len(tramo) > len(mejor):
                mejor = tramo
    return mejor


def _transiciones(datos: Datos, tramos: dict[int, list[int]], p: int):
    """Entretiempo y amarillo de cada cambio de fase, y recorte del verde peatonal.

    El entretiempo lo fijan los vehículos que terminan. El peatón necesita más tiempo para
    despejar, así que su verde termina antes que la fase en vez de alargar el todo rojo.
    """
    inter, amar = [0.0] * p, [0.0] * p
    recorte = {g: 0.0 for g in tramos}
    for k in range(p):
        sig = (k + 1) % p
        terminan = [g for g, t in tramos.items() if len(t) < p and t[-1] == k]
        empiezan = [g for g, t in tramos.items() if len(t) < p and t[0] == sig]
        veh = [g for g in terminan if not datos.grupos[g].peatonal]
        hay_vehiculos = any(
            k in t and not datos.grupos[g].peatonal for g, t in tramos.items()
        )
        tz = {
            g: max((v for h in empiezan if not math.isnan(v := datos.entretiempos[g, h])), default=0)
            for g in terminan
        }
        amar[k] = max((datos.amarillo[g] for g in veh), default=0.0)
        rigen = veh if hay_vehiculos else terminan
        inter[k] = max([amar[k], *(tz[g] for g in rigen)])
        for g in terminan:
            if datos.grupos[g].peatonal:
                recorte[g] = max(0.0, tz[g] - inter[k])
    return inter, amar, recorte


def programar(datos: Datos, secuencia) -> Plan | None:
    """Calcula ciclo y verdes para una secuencia de fases dada como conjuntos de grupos."""
    par, p = datos.par, len(secuencia)
    tramos = {}
    for g in range(len(datos.grupos)):
        tramo = _tramo_continuo([g in f for f in secuencia])
        if not tramo:
            return None
        tramos[g] = tramo
    inter, amar, recorte = _transiciones(datos, tramos, p)

    # Carga y verde mínimo por fase. Primero los grupos con una sola fase; lo que les
    # falte a los que cruzan varias se carga a la fase donde terminan.
    cargas, minimos = [0.0] * p, [1.0] * p
    for g, t in sorted(tramos.items(), key=lambda x: len(x[1])):
        falta_y = datos.carga[g] - sum(cargas[k] for k in t)
        if falta_y > 0:
            cargas[t[-1]] += falta_y
        falta_v = datos.verde_min[g] + recorte[g] - sum(minimos[k] for k in t)
        if falta_v > 0:
            minimos[t[-1]] += falta_v

    ajuste = par.perdida_arranque - par.ganancia_amarillo
    perdido = sum(inter) + p * ajuste
    total_y = sum(cargas)
    # Verde efectivo mínimo = verde mostrado mínimo menos el ajuste de arranque
    min_efectivo = [max(0.0, m - ajuste) for m in minimos]
    requerido = ciclo_rilsa(perdido, cargas, min_efectivo, par.saturacion_objetivo)
    teorico = {
        "webster": ciclo_webster(perdido, total_y),
        "rilsa": requerido,
        "fijo": par.ciclo_fijo,
    }[par.metodo_ciclo]
    piso = sum(inter) + sum(minimos)
    problemas = []
    if par.metodo_ciclo == "fijo":
        ciclo = float(round(teorico))
        if ciclo < piso:
            problemas.append(
                f"El ciclo fijo de {ciclo:.0f} s no alcanza para los mínimos; se usó {piso:.0f} s."
            )
            ciclo = piso
    else:
        ciclo = min(max(teorico, piso, par.ciclo_minimo), max(par.ciclo_maximo, piso))
        m = max(1, int(par.multiplo_ciclo))
        redondo = math.ceil(ciclo / m - 1e-9) * m
        ciclo = float(redondo if redondo <= par.ciclo_maximo else math.ceil(ciclo - 1e-9))
    if ciclo > par.ciclo_maximo:
        problemas.append(
            f"Los verdes mínimos y entretiempos suman {piso:.0f} s, más que el ciclo máximo."
        )
    if total_y >= 1:
        problemas.append(f"La demanda supera la capacidad: Y = {total_y:.2f}.")
    elif teorico > par.ciclo_maximo and par.metodo_ciclo != "fijo":
        problemas.append(
            f"El ciclo teórico es {teorico:.0f} s; se limitó a {par.ciclo_maximo:.0f} s."
        )

    efectivos = repartir_verde(ciclo - perdido, cargas, min_efectivo)
    verdes = _a_enteros([e + ajuste for e in efectivos], minimos)
    verdes[int(np.argmax(verdes))] += round(ciclo - sum(inter) - sum(verdes))
    fases = [
        Fase(
            sorted(g for g, t in tramos.items() if k in t),
            float(verdes[k]), float(amar[k]), float(inter[k] - amar[k]), cargas[k], minimos[k],
        )
        for k in range(p)
    ]
    plan = Plan(fases, ciclo, {}, total_y, perdido, teorico, requerido, problemas)
    plan.ventanas = _ventanas(plan, tramos, recorte)
    return plan


def _ventanas(plan: Plan, tramos, recorte) -> dict[int, tuple[float, float]]:
    p, ventanas = len(plan.fases), {}
    for g, t in tramos.items():
        if len(t) == p:
            ventanas[g] = (0.0, plan.ciclo)
            continue
        dur = sum(plan.fases[k].verde for k in t) + sum(plan.fases[k].entretiempo for k in t[:-1])
        ventanas[g] = (float(plan.inicio_fase(t[0])), float(dur - recorte.get(g, 0.0)))
    return ventanas


def plan_manual(datos: Datos, fases: list[Fase]) -> Plan:
    """Arma un plan con los tiempos que da el usuario, sin optimizar."""
    p = len(fases)
    tramos, problemas = {}, []
    for g, grupo in enumerate(datos.grupos):
        activa = [g in f.grupos for f in fases]
        if not any(activa):
            problemas.append(f"El grupo {grupo.nombre} no recibe verde en ninguna fase.")
            continue
        tramos[g] = _tramo_continuo(activa)
        if len(tramos[g]) < sum(activa):
            problemas.append(
                f"El grupo {grupo.nombre} tiene verdes separados; se evalúa solo el más largo."
            )
    recorte = {g: 0.0 for g in tramos}
    ciclo = sum(f.verde + f.entretiempo for f in fases)
    plan = Plan(fases, ciclo, {}, problemas=problemas)
    plan.ventanas = _ventanas(plan, tramos, recorte)
    # El peatón debe dejar de entrar a tiempo: se descuenta lo que falte para su despeje.
    for g, (ini, dur) in list(plan.ventanas.items()):
        if datos.grupos[g].peatonal and dur < ciclo:
            falta = max((n - h for n, h in _holguras(datos, plan, g)), default=0.0)
            plan.ventanas[g] = (ini, max(0.0, dur - max(0.0, falta)))
    plan.tiempo_perdido = sum(f.entretiempo for f in fases) + p * (
        datos.par.perdida_arranque - datos.par.ganancia_amarillo
    )
    for f in fases:
        propios = [datos.carga[g] for g in f.grupos if len(tramos.get(g, [])) == 1]
        f.carga = max(propios, default=0.0)
    plan.carga_total = sum(f.carga for f in fases)
    plan.ciclo_teorico = ciclo_webster(plan.tiempo_perdido, plan.carga_total)
    plan.ciclo_requerido = ciclo_rilsa(
        plan.tiempo_perdido, [f.carga for f in fases], [1.0] * p, datos.par.saturacion_objetivo
    )
    return plan


def _holguras(datos: Datos, plan: Plan, g: int):
    """(necesario, disponible) entre el fin del verde de g y el inicio de cada conflicto."""
    ini, dur = plan.ventanas[g]
    for h, (ini_h, dur_h) in plan.ventanas.items():
        if h == g or math.isnan(datos.entretiempos[g, h]) or dur_h >= plan.ciclo:
            continue
        if _se_solapan(plan, g, h) and datos.conflictos[g, h] == PERMITIDO:
            continue
        yield datos.entretiempos[g, h], (ini_h - ini - dur) % plan.ciclo


def _se_solapan(plan: Plan, g: int, h: int) -> bool:
    (a, da), (b, db) = plan.ventanas[g], plan.ventanas[h]
    return (b - a) % plan.ciclo < da or (a - b) % plan.ciclo < db


def verificar(datos: Datos, plan: Plan) -> list[str]:
    """Comprueba sobre la línea de tiempo final todos los pares de grupos en conflicto."""
    fallas = []
    for g in plan.ventanas:
        gg = datos.grupos[g].nombre
        ini, dur = plan.ventanas[g]
        if dur < datos.verde_min[g] - 1e-6:
            fallas.append(f"Grupo {gg}: verde de {dur:.0f} s, mínimo {datos.verde_min[g]:.0f} s.")
        for h in plan.ventanas:
            if g == h or datos.conflictos[g, h] == COMPATIBLE:
                continue
            hh = datos.grupos[h].nombre
            if _se_solapan(plan, g, h):
                if datos.conflictos[g, h] == INCOMPATIBLE and g < h:
                    fallas.append(f"Los grupos {gg} y {hh} están en conflicto y coinciden en verde.")
                continue
            tz = datos.entretiempos[g, h]
            hueco = (plan.ventanas[h][0] - ini - dur) % plan.ciclo
            if not math.isnan(tz) and hueco < tz - 1e-6:
                fallas.append(
                    f"De {gg} a {hh} pasan {hueco:.0f} s y el entretiempo mínimo es {tz:.0f} s."
                )
    return fallas


def alternativas(datos: Datos, demora, cuantas: int = 5) -> list[Plan]:
    """Mejores planes, ordenados por la demora media que calcula la función `demora`.

    Devuelve primero los que cumplen todos los mínimos dentro del ciclo máximo y, de cada
    conjunto de fases, solo el mejor orden.
    """
    n = len(datos.grupos)
    cliques = cliques_maximales(datos.conflictos)
    conjuntos = conjuntos_de_fases(cliques, n, max(1, int(datos.par.max_fases)))

    def cota(conj):
        """Estimación rápida para descartar: ciclo de Webster con el orden dado."""
        plan = programar(datos, conj)
        if plan is None:
            return (math.inf, math.inf)
        return (max(0.0, plan.carga_total - 0.95), min(plan.ciclo_teorico, 1e6))

    planes, ordenes = [], 0
    for conj in sorted(conjuntos, key=cota)[:MAX_EVALUADOS]:
        if ordenes >= MAX_ORDENES:
            break
        ordenes += math.factorial(len(conj) - 1)
        candidatos = []
        for resto in permutations(conj[1:]):
            plan = programar(datos, (conj[0], *resto))
            if plan is not None and not verificar(datos, plan):
                excede = plan.ciclo > datos.par.ciclo_maximo and datos.par.metodo_ciclo != "fijo"
                candidatos.append(((excede, demora(plan), plan.ciclo, len(plan.fases)), plan))
        if candidatos:
            planes.append(min(candidatos, key=lambda c: c[0]))
    planes.sort(key=lambda c: c[0])
    return [p for _, p in planes[:cuantas]]
