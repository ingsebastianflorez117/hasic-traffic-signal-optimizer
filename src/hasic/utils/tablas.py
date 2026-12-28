"""Tablas de resultados como DataFrame. Las comparten la interfaz, el Excel y el PDF."""

from __future__ import annotations

import math

import pandas as pd

from ..core.codificacion import NOMBRE_ACCESO, NOMBRE_GIRO, codigo
from ..core.conflictos import INCOMPATIBLE, PERMITIDO
from ..core.demanda import flujo_equivalente
from ..core.entretiempos import longitud_cruce
from ..core.modelo import TIPOS_VEHICULO, Volumen
from ..core.motor import PlanEvaluado, Resultado


def _num(x: float, dec: int = 1):
    if not math.isfinite(x):
        return "∞"
    return round(float(x), dec) if dec else round(float(x))


def volumenes(res: Resultado) -> pd.DataFrame:
    filas = []
    for a, g in res.inter.movimientos():
        v = res.inter.accesos[a].volumenes.get(g, Volumen())
        filas.append({
            "Movimiento": codigo(a, g), "Acceso": NOMBRE_ACCESO[a], "Giro": NOMBRE_GIRO[g],
            **{t.capitalize(): v_t for t in TIPOS_VEHICULO for v_t in [getattr(v, t)]},
            "Total (veh/h)": v.total, "FHP": v.fhp,
            "Flujo (ADE/h)": _num(flujo_equivalente(v, res.inter.parametros), 0),
        })
    return pd.DataFrame(filas)


def peatones(res: Resultado) -> pd.DataFrame:
    filas = []
    for g in res.grupos:
        if g.peatonal:
            c = res.inter.accesos[g.acceso].cebra
            i = res.grupos.index(g)
            filas.append({
                "Movimiento": g.nombre, "Acceso": NOMBRE_ACCESO[g.acceso], "Ancho (m)": c.ancho,
                "Longitud (m)": _num(longitud_cruce(res.geo, g.acceso)),
                "Volumen (peat/h)": c.volumen, "Verde mínimo (s)": _num(res.datos.verde_min[i], 0),
            })
    return pd.DataFrame(filas)


def matriz_conflictos(res: Resultado) -> pd.DataFrame:
    marca = {INCOMPATIBLE: "X", PERMITIDO: "P"}
    n = [g.nombre for g in res.grupos]
    datos = [["—" if i == j else marca.get(v, "") for j, v in enumerate(f)]
             for i, f in enumerate(res.conflictos)]
    return pd.DataFrame(datos, index=n, columns=n)


def matriz_entretiempos(res: Resultado) -> pd.DataFrame:
    n = [g.nombre for g in res.grupos]
    datos = [["—" if i == j else "" if math.isnan(v) else int(v) for j, v in enumerate(f)]
             for i, f in enumerate(res.entretiempos)]
    return pd.DataFrame(datos, index=n, columns=n, dtype=object)


def detalle_entretiempos(res: Resultado, todos: bool = False) -> pd.DataFrame:
    lista = res.detalles if todos else [d for _, _, d in res.detalle_que_rige()]
    return pd.DataFrame([{
        "Despeja": d.despeja, "Entra": d.entra, "Conflicto": d.tipo.capitalize(),
        "Usuario": d.usuario.capitalize(),
        "Carril que despeja": d.carril_despeja, "Carril que entra": d.carril_entra,
        "So (m)": _num(d.s0, 2), "Lveh (m)": d.longitud, "Vr (m/s)": _num(d.v_despeje, 2),
        "tü (s)": d.tu, "tr (s)": _num(d.tr, 2), "Se (m)": _num(d.se, 2),
        "Ve (m/s)": _num(d.v_entrada, 2) if d.v_entrada else "", "te (s)": _num(d.te, 2), "tz (s)": _num(d.tz, 2),
        "tz adoptado (s)": d.tz_redondeado, "Rige el piso": "Sí" if d.ajustado else "",
    } for d in lista])


def carriles(res: Resultado) -> pd.DataFrame:
    return pd.DataFrame([{
        "Carril": f"{c.acceso}{c.indice + 1}", "Grupo": res.grupos[c.grupo].nombre,
        "Flujo q (ADE/h)": _num(c.flujo, 0), "Saturación s (ADE/hv)": _num(c.saturacion, 0),
        "y = q/s": _num(c.carga, 3),
    } for c in res.carriles])


def planeamiento(res: Resultado, ev: PlanEvaluado) -> pd.DataFrame:
    filas = []
    for k, f in enumerate(ev.plan.fases, 1):
        filas.append({
            "Fase": str(k), "Grupos con verde": res.nombres(f.grupos), "y crítico": _num(f.carga, 3),
            "Verde (s)": _num(f.verde, 0), "Amarillo (s)": _num(f.amarillo, 0),
            "Todo rojo (s)": _num(f.todo_rojo, 0),
            "Rojo (s)": _num(ev.plan.ciclo - f.verde - f.amarillo, 0),
            "Duración (s)": _num(f.verde + f.entretiempo, 0),
        })
    return pd.DataFrame(filas)


def grupos(res: Resultado, ev: PlanEvaluado) -> pd.DataFrame:
    filas = []
    for i, g in enumerate(res.grupos):
        if i not in ev.plan.ventanas:
            continue
        ini, dur = ev.plan.ventanas[i]
        continuo = dur >= ev.plan.ciclo
        am = 0.0 if continuo else float(res.datos.amarillo[i])
        filas.append({
            "Grupo": g.nombre, "Descripción": g.descripcion, "Inicio verde (s)": _num(ini, 0),
            "Fin verde (s)": _num((ini + dur) % ev.plan.ciclo, 0), "Verde (s)": _num(dur, 0),
            "Amarillo (s)": _num(am, 0), "Rojo (s)": _num(max(0.0, ev.plan.ciclo - dur - am), 0),
            "Verde mínimo (s)": _num(res.datos.verde_min[i], 0),
        })
    return pd.DataFrame(filas)


def desempeno(res: Resultado, ev: PlanEvaluado) -> pd.DataFrame:
    return pd.DataFrame([{
        "Carril": f"{r.carril.acceso}{r.carril.indice + 1}",
        "Grupo": res.grupos[r.carril.grupo].nombre, "Flujo (ADE/h)": _num(r.carril.flujo, 0),
        "Capacidad (ADE/h)": _num(r.capacidad, 0), "Saturación x": _num(r.saturacion, 2),
        "Demora (s/veh)": _num(r.demora), "Nivel de servicio": r.nivel, "Cola (m)": _num(r.cola, 0),
    } for r in ev.desempeno])


def alternativas(res: Resultado) -> pd.DataFrame:
    filas = []
    todos = [(f"Alternativa {i}", e) for i, e in enumerate(res.planes, 1)]
    if res.existente:
        todos.append(("Plan existente", res.existente))
    for nombre, ev in todos:
        filas.append({
            "Plan": nombre, "Fases": len(ev.plan.fases), "Ciclo (s)": _num(ev.plan.ciclo, 0),
            "Y": _num(ev.plan.carga_total, 3), "L (s)": _num(ev.plan.tiempo_perdido, 0),
            "Saturación crítica": _num(ev.saturacion, 2), "Demora (s/veh)": _num(ev.demora),
            "Nivel": ev.nivel, "Fallas de seguridad": len(ev.fallas),
            "Secuencia": " | ".join(res.nombres(f.grupos) for f in ev.plan.fases),
        })
    return pd.DataFrame(filas)


def hallazgos(lista) -> pd.DataFrame:
    return pd.DataFrame(
        [{"Resultado": h.estado, "Lugar": h.lugar, "Tema": h.tema, "Detalle": h.detalle,
          "Fuente": h.fuente} for h in lista],
        columns=["Resultado", "Lugar", "Tema", "Detalle", "Fuente"],
    )
