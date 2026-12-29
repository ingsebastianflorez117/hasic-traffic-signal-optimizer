"""Tablas de resultados como DataFrame. Las comparten la interfaz, el Excel y el PDF."""

from __future__ import annotations

import math

import pandas as pd

from ..core.codificacion import (
    BICI,
    NOMBRE_ACCESO,
    NOMBRE_GIRO,
    NOMBRE_TIPO,
    codigo,
    codigo_flujo,
    nombre_giro,
)
from ..core.conflictos import (
    COMPATIBLE,
    INCOMPATIBLE,
    PERMITIDO,
    clasificar,
    indice_de_grupos,
    lugares,
)
from ..core.demanda import asignar_demanda, flujo_de_demanda, flujo_equivalente
from ..core.entretiempos import despeje_peatonal, largos_de_tramos, longitud_cruce
from ..core.modelo import TIPOS_VEHICULO, Volumen
from ..core.motor import PlanEvaluado, Resultado


def _num(x: float, dec: int = 1):
    if not math.isfinite(x):
        return "∞"
    return round(float(x), dec) if dec else round(float(x))


def volumenes(res: Resultado) -> pd.DataFrame:
    if res.inter.complejo:
        return _demanda(res)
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


def _demanda(res: Resultado) -> pd.DataFrame:
    return pd.DataFrame([{
        "Movimiento": codigo_flujo(d.acceso, d.giro, d.origen), "Acceso": NOMBRE_ACCESO[d.acceso],
        "Giro": nombre_giro(d.acceso, d.giro),
        "Circula por": f"Carril {NOMBRE_TIPO[d.carril].lower()}" if d.carril else "Ningún carril",
        **{t.capitalize(): float(getattr(d.volumen, t)) for t in TIPOS_VEHICULO},
        "Total por hora": float(d.volumen.total), "FHP": float(d.volumen.fhp),
        "Flujo": _num(flujo_de_demanda(d, res.inter.parametros), 0),
        "Unidad": "bici/h" if d.carril == BICI else "ADE/h",
    } for d in asignar_demanda(res.inter)])


NOTA_CONFLICTOS = "X: exige fases separadas. P: permitido cediendo el paso."
NOTA_COMPATIBILIDAD = ("I: incompatible, exige fases separadas. P: permitido cediendo el paso. "
                       "D: solo hay divergencia, no exige fase propia; en la diagonal, los movimientos "
                       "del grupo se separan entre sí.")
VEHICULARES = ("cruce", "convergencia", "divergencia")


def nota_matriz(res: Resultado) -> str:
    return NOTA_COMPATIBILIDAD if res.inter.complejo else NOTA_CONFLICTOS


def nota_puntos(res: Resultado) -> str:
    x, m, d = (contar(res, t) for t in VEHICULARES)
    return (f"X: cruce ({x}). M: convergencia ({m}). D: divergencia ({d}). Se cuenta un punto por cada par "
            "de trayectorias; varios pares pueden coincidir en el mismo lugar.")


LETRA_PUNTO = {"cruce": "X", "convergencia": "M", "divergencia": "D", "proximidad": "Proximidad",
               "peatonal": "Peatonal"}


def puntos_conflicto(res: Resultado, tipos=VEHICULARES) -> pd.DataFrame:
    """Un renglón por punto. X es cruce, M es convergencia y D es divergencia."""
    filas = []
    for p in sorted((p for p in res.puntos if p.tipo in tipos), key=lambda p: tipos.index(p.tipo)):
        ta, tb = p.tray_a, p.tray_b
        filas.append({
            "N.º": len(filas) + 1, "Tipo": LETRA_PUNTO[p.tipo],
            "Movimiento A": codigo(ta.acceso, ta.giro), "Usuario A": p.usuarios[0],
            "Carril A": f"{ta.acceso}{ta.carril + 1}",
            "Movimiento B": codigo(tb.acceso, tb.giro) if tb else p.b, "Usuario B": p.usuarios[1],
            "Carril B": f"{tb.acceso}{tb.carril + 1}" if tb else "cebra",
            "x (m)": _num(p.x, 2), "y (m)": _num(p.y, 2),
            "Tratamiento": TRATAMIENTO[clasificar(res.geo, p)],
        })
    return pd.DataFrame(filas)


TRATAMIENTO = {INCOMPATIBLE: "Fases separadas", PERMITIDO: "Cede el paso", COMPATIBLE: "Misma fase"}


def resumen_puntos(res: Resultado) -> pd.DataFrame:
    """Cuántos pares de trayectorias y en cuántos lugares distintos hay de cada tipo."""
    nombres = zip(VEHICULARES, ("Cruce", "Convergencia", "Divergencia"))
    return pd.DataFrame([{
        "Tipo": f"{LETRA_PUNTO[t]}: {n}", "Puntos": contar(res, t), "Lugares": lugares(res.puntos, t),
    } for t, n in nombres])


def puntos_entre_grupos(res: Resultado) -> pd.DataFrame:
    """Matriz con el número de puntos X, M y D entre cada par de grupos vehiculares."""
    de, nombres = indice_de_grupos(res.grupos), [g.nombre for g in res.grupos if not g.peatonal]
    cuenta = [[{t: 0 for t in VEHICULARES} for _ in nombres] for _ in nombres]
    for p in res.puntos:
        if p.tipo in VEHICULARES:
            i, j = (de[c] for c in p.claves)
            for a, b in {(i, j), (j, i)}:
                cuenta[a][b][p.tipo] += 1
    datos = [[" ".join(f"{n}{LETRA_PUNTO[t]}" for t, n in c.items() if n) for c in f] for f in cuenta]
    return pd.DataFrame(datos, index=nombres, columns=nombres)


def movimientos_rotacionales(res: Resultado) -> pd.DataFrame:
    """En una glorieta, el recorrido de cada movimiento y su código equivalente en RILSA."""
    geo, filas = res.geo, []
    for t in geo.trayectorias:
        antihorario = [*reversed(geo.orden)]
        i, j = antihorario.index(t.acceso), antihorario.index(t.salida)
        n = (j - i) % len(antihorario) or len(antihorario)
        filas.append({
            "Movimiento rotacional": f"{t.acceso}→{t.salida}, {n}.ª salida", "Equivalente RILSA": t.codigo,
            "Giro equivalente": nombre_giro(t.acceso, t.giro), "Carril de entrada": t.clave,
            "Carril del anillo": f"{t.arco.carril + 1} de {len(geo.anillo.radios)}, desde la isla",
            "Arco (grados)": _num(t.arco.giro, 0), "Recorrido en el anillo (m)": _num(t.arco.s_fin - t.arco.s_ini),
        })
    return pd.DataFrame(filas)


def conflictos_por_usuario(res: Resultado) -> pd.DataFrame:
    """Número de puntos X, M y D para cada par de usuarios."""
    cuenta: dict[tuple[str, str], dict[str, int]] = {}
    orden = ("vehicle", "brt", "bici", "ped")
    for p in res.puntos:
        par = tuple(sorted(p.usuarios, key=orden.index))
        c = cuenta.setdefault(par, dict.fromkeys(LETRA_PUNTO, 0))
        c[p.tipo] += 1
    return pd.DataFrame([{
        "Usuarios": f"{a} y {b}", "Cruces X": c["cruce"], "Convergencias M": c["convergencia"],
        "Divergencias D": c["divergencia"],
        "Proximidad": c["proximidad"], "Con peatones": c["peatonal"],
    } for (a, b), c in sorted(cuenta.items(), key=lambda x: [orden.index(u) for u in x[0]])])


def contar(res: Resultado, tipo: str) -> int:
    return sum(p.tipo == tipo for p in res.puntos)


def peatones(res: Resultado) -> pd.DataFrame:
    filas = []
    for g in res.grupos:
        if g.peatonal:
            c = res.inter.accesos[g.acceso].cebra
            i = res.grupos.index(g)
            filas.append({
                "Movimiento": g.nombre, "Acceso": NOMBRE_ACCESO[g.acceso], "Ancho (m)": c.ancho,
                "Longitud (m)": _num(longitud_cruce(res.geo, g.acceso)),
                **({"Tramos (m)": " + ".join(f"{x:.1f}" for x in largos_de_tramos(res.geo, g.acceso)),
                    "Despeje (s)": despeje_peatonal(res.geo, g.acceso)} if res.inter.complejo else {}),
                "Volumen (peat/h)": c.volumen, "Verde mínimo (s)": _num(res.datos.verde_min[i], 0),
            })
    return pd.DataFrame(filas)


def matriz_conflictos(res: Resultado) -> pd.DataFrame:
    # En el editor geométrico la X se reserva para los puntos de cruce.
    marca = {INCOMPATIBLE: "I" if res.inter.complejo else "X", PERMITIDO: "P"}
    n = [g.nombre for g in res.grupos]
    datos = [["—" if i == j else marca.get(v, "") for j, v in enumerate(f)]
             for i, f in enumerate(res.conflictos)]
    if res.inter.complejo:
        de = indice_de_grupos(res.grupos)
        for i, j in ([de[c] for c in p.claves] for p in res.puntos if p.tipo == "divergencia"):
            if datos[i][j] in ("", "—"):
                datos[i][j] = datos[j][i] = "D"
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
        "Carril": f"{c.acceso}{c.indice + 1}",
        **({"Tipo": NOMBRE_TIPO[c.tipo]} if res.inter.complejo else {}),
        "Grupo": res.grupos[c.grupo].nombre,
        "Flujo q (ADE/h)": _num(c.flujo, 0), "Saturación s (ADE/hv)": _num(c.saturacion, 0),
        "y = q/s": _num(c.carga, 3),
    } for c in res.carriles])


def planeamiento(res: Resultado, ev: PlanEvaluado) -> pd.DataFrame:
    filas = []
    for k, f in enumerate(ev.plan.fases, 1):
        filas.append({
            "Fase": str(k), "Grupos con verde": res.nombres(g for g in f.grupos if res.grupos[g].semaforo), "y crítico": _num(f.carga, 3),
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
        if not g.semaforo:
            filas.append({"Grupo": g.nombre, "Descripción": g.descripcion, **dict.fromkeys(
                ("Inicio verde (s)", "Fin verde (s)", "Verde (s)", "Amarillo (s)", "Rojo (s)",
                 "Verde mínimo (s)"), "")})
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


NOTA_BICI = "En los carriles bici, el flujo y la capacidad van en bicicletas por hora."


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
            "Secuencia": " | ".join(
                res.nombres(g for g in f.grupos if res.grupos[g].semaforo) for f in ev.plan.fases),
        })
    return pd.DataFrame(filas)


def hallazgos(lista) -> pd.DataFrame:
    return pd.DataFrame(
        [{"Resultado": h.estado, "Lugar": h.lugar, "Tema": h.tema, "Detalle": h.detalle,
          "Fuente": h.fuente} for h in lista],
        columns=["Resultado", "Lugar", "Tema", "Detalle", "Fuente"],
    )
