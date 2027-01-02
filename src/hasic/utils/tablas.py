"""Tablas de resultados como DataFrame. Las comparten la interfaz, el Excel y el PDF."""

from __future__ import annotations

import math

import pandas as pd

from ..core.codificacion import (
    BICI,
    CICLO,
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
from ..core.demanda import (
    asignar_demanda,
    flujo_de_demanda,
    flujo_en_el_anillo,
    flujo_equivalente,
    secciones_del_anillo,
)
from ..core.desempeno import LIMITES_CEDIENDO, LIMITES_NIVEL, nivel_de_servicio
from ..core.entretiempos import despeje_peatonal, largos_de_tramos, longitud_cruce
from ..core.modelo import TIPOS_VEHICULO, Volumen
from ..core.motor import PlanEvaluado, Resultado
from .planta import cabezas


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
        "Flujo": _num((flujo_en_el_anillo if res.inter.sin_semaforo(d.acceso) and d.carril != BICI
                       else flujo_de_demanda)(d, res.inter.parametros), 0),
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
            "Carril del anillo": f"{t.arco.carril + 1} de {len(geo.anillo.radios)}, desde la isla" if t.arco
            else "Senda ciclista exterior" if t.senda else "Directo por la avenida",
            "Arco (grados)": _num(t.arco.giro, 0) if t.arco else "",
            "Recorrido en el anillo (m)": _num(t.arco.s_fin - t.arco.s_ini) if t.arco else "",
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
                "Movimiento": g.nombre, "Acceso": NOMBRE_ACCESO[g.acceso],
                "Ancho (m)": c.ciclo.ancho if g.parte == CICLO else c.ancho,
                "Longitud (m)": _num(longitud_cruce(res.geo, g.acceso)
                                     if not g.parte else sum(largos_de_tramos(res.geo, g.acceso, g.nombre))),
                **({"Tramos (m)": " + ".join(f"{x:.1f}" for x in largos_de_tramos(res.geo, g.acceso, g.nombre)),
                    "Despeje (s)": despeje_peatonal(res.geo, g.acceso, g.nombre)} if res.inter.complejo else {}),
                "Volumen (peat/h)": "" if g.parte == CICLO else c.volumen, "Verde mínimo (s)": _num(res.datos.verde_min[i], 0),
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


def vissim_grupos(res: Resultado, ev: PlanEvaluado) -> pd.DataFrame:
    """Lo que lleva el .sig nuevo: un grupo de señales por fila, con el plan elegido."""
    from . import vissim as v

    filas = []
    for g in v.grupos_nuevos(res):
        grupo = res.grupos[g.propio]
        verde, rojo = v.tiempos(res, ev.plan, g.propio)
        am, ra = v.fijos(res, g.propio, ev.plan)
        filas.append({
            "N.º": g.id, "Grupo de señales": g.nombre, "Grupo de HASIC": grupo.nombre, "Descripción": grupo.descripcion,
            "Inicio del verde (s)": verde, "Inicio del rojo (s)": rojo,
            "Verde mínimo (s)": _num(res.datos.verde_min[g.propio], 0),
            "Final del verde": f"Intermitente {am} s" if grupo.peatonal else f"Amarillo {am} s",
            "Rojo y amarillo (s)": ra or "",
        })
    return pd.DataFrame(filas)


def vissim_revision(res: Resultado, revision) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(pareja de cada grupo de un .sig existente, tiempos que no alcanzan lo calculado)."""
    parejas = pd.DataFrame([{
        "N.º": g.id, "Grupo del .sig": g.nombre,
        "Grupos de HASIC": ", ".join(res.grupos[i].nombre for i in g.grupos) or "Sin pareja"} for g in revision.grupos])
    filas = pd.DataFrame([{
        "Programa": programa, "Grupos": grupos, "Revisión": tema,
        "Tiene (s)": "—" if tiene is None else _num(tiene), "HASIC calcula (s)": _num(necesita)}
        for programa, grupos, tema, tiene, necesita in revision.filas])
    return parejas, filas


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


NOTA_DEMORA = (
    "Demora de cada carril (HCM 2000): d = d1 + d2. d1 = 0,5·C·(1 - g/C)² / (1 - mín(1; x)·g/C) es la espera por el "
    "rojo. d2 = 900·T·[(x - 1) + raíz((x - 1)² + 4·x/(c·T))] es la de las llegadas al azar, con T = 0,25 h. "
    "Capacidad c = s·g/C y saturación x = q/c. La demora de la intersección es el promedio ponderado por el flujo, "
    "Σ(q·d)/Σq. Nivel de servicio: A hasta 10 s, B 20, C 35, D 55, E 80 y F más de 80 s o x mayor que 1.")
NOTA_BRECHAS = (
    "Entradas de glorieta sin semáforo ({modelo}): c = A·e^(-B·vc) por carril, donde vc es el flujo que circula "
    "frente a la entrada, en ADE/h. Demora de control: d = d1 + d2, con d1 = 3600/c + 5·mín(x; 1) y d2 = 900·T·[(x - 1) + "
    "raíz((x - 1)² + (3600/c)·x/(450·T))], T = 0,25 h. Nivel de servicio: A hasta 10 s, B 15, C 25, D 35, E 50 y F más "
    "de 50 s o x mayor que 1. La cola es la del percentil 95. Equivalencias en glorietas del INVIAS (2008), tabla 6.9: bus y "
    "camión 2,8, motocicleta 0,75 y bicicleta 0,5; el bus BRT usa la de Parámetros. "
    "No se descuenta el efecto de los peatones sobre la entrada.")
NOTA_CANAL = (
    "Canal de la derecha que cede el paso: capacidad por aceptación de brechas c = A·e^(-B·vc), de Siegloch, con brecha crítica "
    "de 6,2 s y tiempo de seguimiento de 3,3 s (HCM), donde vc es el flujo que llega a la misma salida. Su demora de control y "
    "su cola se calculan como las de una entrada sin semáforo.")
NOTA_CEBRAS = (
    "La demora incluye la espera ante la cebra de la entrada; no incluye la de ceder el paso al anillo ni la de la cebra de la "
    "salida. Revise que la cola de la salida no llegue al anillo.")
MODELOS = {"hcm2010": "NCHRP 672 y HCM 2010", "hcm6": "HCM, 6.ª edición"}
NOTA_SECCIONES = (
    "Capacidad de cada tramo del anillo según el INVIAS (2008), numeral 6.3.1.3: Qp = 160·W·(1 + e/W)/(1 + W/L), en "
    "vehículos mixtos por hora, con e = (e1 + e2)/2, el promedio del ancho de la entrada y el del anillo.")


def nota_demora(res: Resultado) -> str:
    """Fórmulas de demora que se usaron: con semáforo, cediendo el paso o las dos."""
    ceden = {c.cede for c in res.carriles}
    notas = [NOTA_DEMORA] if False in ceden or not ceden else []
    if res.inter.solo_cebras:
        notas.append(NOTA_CEBRAS)
    if True in ceden and not res.inter.glorieta:
        notas.append(NOTA_CANAL)
    elif True in ceden:
        notas.append(NOTA_BRECHAS.format(modelo=MODELOS[res.inter.glorieta.capacidad]))
    return " ".join(notas)


def entradas_cediendo(res: Resultado, ev: PlanEvaluado) -> pd.DataFrame:
    """Aceptación de brechas en cada carril de entrada que cede el paso."""
    return pd.DataFrame([{
        "Carril": f"{r.carril.acceso}{r.carril.indice + 1}", "Tipo": NOMBRE_TIPO[r.carril.tipo],
        "Circulante vc (ADE/h)": _num(r.carril.circulante, 0) if r.carril.brecha else "",
        "A": r.carril.brecha[0] if r.carril.brecha else "",
        "B": f"{r.carril.brecha[1]:.5f}" if r.carril.brecha else "Usa la senda",
        "Capacidad c": _num(r.capacidad, 0), "Flujo q": _num(r.carril.flujo, 0),
        "x = q/c": _num(r.saturacion, 2), "Demora de control (s/veh)": _num(r.demora), "Nivel": r.nivel,
        "Cola 95 % (m)": _num(r.cola, 0),
    } for r in ev.desempeno if r.carril.cede])


def entrecruzamiento(res: Resultado) -> pd.DataFrame:
    """Tramos del anillo entre una entrada y la salida siguiente (INVIAS 2008)."""
    return pd.DataFrame([{
        "Tramo": f"{s.acceso} a {s.siguiente}", "W (m)": _num(s.ancho, 2), "L (m)": _num(s.largo, 1),
        "W/L": _num(s.relacion, 2), "e (m)": _num(s.entrada, 2), "Capacidad Qp (veh/h)": _num(s.capacidad, 0),
        "Demanda (veh/h)": _num(s.demanda, 0), "Demanda/Qp": _num(s.demanda / s.capacidad, 2),
    } for s in secciones_del_anillo(res.geo)])


def _fase_de(ev: PlanEvaluado, grupo: int) -> str:
    return ", ".join(str(k) for k, f in enumerate(ev.plan.fases, 1) if grupo in f.grupos)


def _total_demora(ev: PlanEvaluado) -> float:
    return sum(r.demora * r.carril.flujo for r in ev.desempeno if r.carril.flujo) or 1.0


def desglose_demora(res: Resultado, ev: PlanEvaluado) -> pd.DataFrame:
    """De dónde sale la demora de cada carril y cuánto pesa en la de la intersección."""
    total, filas = _total_demora(ev), []
    for r in ev.desempeno:
        c = r.carril
        semaforo = res.grupos[c.grupo].semaforo
        filas.append({
            "Carril": f"{c.acceso}{c.indice + 1}", "Movimientos": ", ".join(c.flujos),
            "Fase": _fase_de(ev, c.grupo) if semaforo else "Cede el paso", "q": _num(c.flujo, 0),
            "s": "" if c.cede else _num(c.saturacion, 0), "Verde g (s)": "" if c.cede else _num(r.verde_efectivo, 0),
            "g/C": "" if c.cede else _num(r.verde_efectivo / ev.plan.ciclo, 3), "c = s·g/C": _num(r.capacidad, 0),
            "x = q/c": _num(r.saturacion, 2), "d1 (s)": _num(r.d1), "d2 (s)": _num(r.d2),
            "d (s/veh)": _num(r.demora), "Nivel": r.nivel,
            "Aporte (%)": _num(100 * r.demora * c.flujo / total) if c.flujo else 0.0,
        })
    return pd.DataFrame(filas)


def _agrupar_demora(ev: PlanEvaluado, claves) -> dict:
    """Flujo, flujo por demora y saturación mayor de cada clave que devuelve `claves(carril)`."""
    suma: dict = {}
    for r in ev.desempeno:
        for clave, q in claves(r.carril):
            f, d, x = suma.get(clave, (0.0, 0.0, 0.0))
            suma[clave] = (f + q, d + (q * r.demora if q else 0.0), max(x, r.saturacion if q else 0.0))
    return suma


def _filas_demora(suma: dict, total: float, ceden=()) -> list[dict]:
    """`ceden` son las claves cuyo nivel usa los límites de las entradas sin semáforo."""
    return [{"Flujo q": _num(q, 0), "Saturación x": _num(x, 2), "Demora (s/veh)": _num(d / q if q else 0.0),
             "Nivel": nivel_de_servicio(d / q, x, k in ceden) if q else "", "Aporte (%)": _num(100 * d / total)}
            for k, (q, d, x) in suma.items()]


def demora_por_movimiento(res: Resultado, ev: PlanEvaluado) -> pd.DataFrame:
    suma = _agrupar_demora(ev, lambda c: c.flujos.items())
    fase = {m: "Cede el paso" if c.cede else _fase_de(ev, c.grupo) for c in res.carriles for m in c.flujos}
    ceden = {m for c in res.carriles if c.cede for m in c.flujos}
    return pd.DataFrame([{"Movimiento": m, "Fase": fase[m], **f}
                         for m, f in zip(suma, _filas_demora(suma, _total_demora(ev), ceden))])


def demora_por_fase(res: Resultado, ev: PlanEvaluado) -> pd.DataFrame:
    """Un grupo que cruza varias fases aparece con todas ellas."""
    suma = _agrupar_demora(ev, lambda c: [("Cede el paso" if c.cede else _fase_de(ev, c.grupo), c.flujo)])
    filas = zip(suma, _filas_demora(suma, _total_demora(ev), {"Cede el paso"}))
    return pd.DataFrame([{"Fase": k, **f} for k, f in sorted(filas, key=lambda x: x[0])])


def explicar_nivel(res: Resultado, ev: PlanEvaluado) -> str:
    """Por qué el plan tiene ese nivel de servicio, con sus propios números."""
    con_flujo = [r for r in ev.desempeno if r.carril.flujo]
    if not con_flujo:
        return "No hay volúmenes: sin demanda no hay demora."
    if not math.isfinite(ev.demora):
        return "Hay demanda en un carril sin verde: la demora no tiene límite y el nivel es F."
    texto = f"Nivel {ev.nivel}: la demora media es de {ev.demora:.1f} s por vehículo"
    if ev.saturacion > 1:
        lugar = "en las brechas del anillo" if ev.sin_semaforos else "en el verde disponible"
        return (f"{texto} y la saturación crítica, {ev.saturacion:.2f}, pasa de 1. La demanda no cabe {lugar} "
                "y por eso el nivel es F.")
    if ev.sin_semaforos:
        return _explicar_brechas(texto, ev, con_flujo)
    tope = next((lim for lim, n in LIMITES_NIVEL if n == ev.nivel), None)
    texto += f"; ese nivel llega hasta {tope} s." if tope else ", más de los 80 s del nivel E."
    flujo = sum(r.carril.flujo for r in con_flujo)
    d1 = sum(r.d1 * r.carril.flujo for r in con_flujo) / flujo
    verdes = [r.verde_efectivo for r in con_flujo]
    texto += (f" La saturación crítica es {ev.saturacion:.2f}: la demanda cabe en el verde disponible, y la demora no "
              f"viene de falta de capacidad. {d1:.1f} s ({100 * d1 / (ev.demora or 1):.0f} %) son la espera por el rojo: con un "
              f"ciclo de {ev.plan.ciclo:.0f} s, cada carril tiene entre {min(verdes):.0f} y {max(verdes):.0f} s de verde.")
    perdido = 100 * ev.plan.tiempo_perdido / ev.plan.ciclo
    return texto + f" Los entretiempos ocupan {ev.plan.tiempo_perdido:.0f} s del ciclo ({perdido:.0f} %)."


def _explicar_brechas(texto: str, ev: PlanEvaluado, con_flujo) -> str:
    tope = next((lim for lim, n in LIMITES_CEDIENDO if n == ev.nivel), None)
    texto += f"; sin semáforo, ese nivel llega hasta {tope} s." if tope else ", más de los 50 s del nivel E sin semáforo."
    peor = max(con_flujo, key=lambda r: r.saturacion)
    c = peor.carril
    texto += f" La entrada más cargada es {c.acceso}{c.indice + 1}, con saturación {peor.saturacion:.2f} y {peor.demora:.1f} s."
    if c.brecha:
        texto += (f" Frente a ella circulan {c.circulante:.0f} ADE/h y por eso su capacidad es de "
                  f"{peor.capacidad:.0f} por hora.")
    return texto


def semaforos(res: Resultado) -> pd.DataFrame:
    """Cabezas semafóricas vehiculares y peatonales de cada acceso, y dónde van."""
    filas = []
    for a, g in res.geo.accesos.items():
        acc = res.inter.accesos[a]
        desde = "la cebra" if g.cebra_fin is not None else "el borde del cruce"
        for k, c in enumerate(cabezas(res.geo, a), 1):
            grupo = [x.nombre for x in res.grupos if x.acceso == a and not (x.peatonal or x.salida) and x.semaforo and x.tipo == c.tipo]
            filas.append({
                "Acceso": NOMBRE_ACCESO[a], "Cabeza": f"{a}-{k}", "Controla": ", ".join(grupo), "Ubicación": c.lugar,
                "Al eje (m)": _num(c.lateral, 2), "De la línea al semáforo (m)": _num(acc.avance_semaforo, 2),
                "Línea de parada": f"A {acc.distancia_detencion:.2f} m de {desde}",
            })
        for x in res.grupos:
            if x.acceso != a or not (x.peatonal or x.salida) or not x.semaforo or not acc.cebra.caras_peatonales:
                continue
            if x.salida:
                cabeza, lugar = f"Salida: {acc.caras_semaforo}", "Antes de la cebra, del lado del anillo"
            else:
                cabeza = ("Ciclistas: 2" if x.parte == CICLO else f"Peatonales: {acc.cebra.caras_peatonales}")
                lugar = f"Extremos de la {'cicloruta' if x.parte == CICLO else 'cebra'}"
                lugar = lugar.replace("la cebra", "su parte de la cebra") if x.parte not in ("", CICLO) else lugar
            filas.append({
                "Acceso": NOMBRE_ACCESO[a], "Cabeza": cabeza, "Controla": x.nombre,
                "Ubicación": lugar, "Al eje (m)": "", "De la línea al semáforo (m)": "",
                "Línea de parada": "",
            })
    return pd.DataFrame(filas)


NOMBRE_SIN_SEMAFOROS = "Sin semáforos, cediendo el paso"


def alternativas(res: Resultado) -> pd.DataFrame:
    filas = []
    todos = [(f"Alternativa {i}", e) for i, e in enumerate(res.planes, 1)]
    if res.existente:
        todos.append(("Plan existente", res.existente))
    for nombre, ev in todos:
        if ev.sin_semaforos:
            filas.append({
                "Plan": NOMBRE_SIN_SEMAFOROS, "Fases": "—", "Ciclo (s)": "—", "Y": "—", "L (s)": "—",
                "Saturación crítica": _num(ev.saturacion, 2), "Demora (s/veh)": _num(ev.demora), "Nivel": ev.nivel,
                "Fallas de seguridad": len(ev.fallas), "Secuencia": "Todas las entradas ceden el paso",
            })
            continue
        filas.append({
            "Plan": nombre, "Fases": len(ev.plan.fases), "Ciclo (s)": _num(ev.plan.ciclo, 0),
            "Y": _num(ev.plan.carga_total, 3), "L (s)": _num(ev.plan.tiempo_perdido, 0),
            "Saturación crítica": _num(ev.saturacion, 2), "Demora (s/veh)": _num(ev.demora),
            "Nivel": ev.nivel, "Fallas de seguridad": len(ev.fallas),
            "Secuencia": " | ".join(
                res.nombres(g for g in f.grupos if res.grupos[g].semaforo) for f in ev.plan.fases),
        })
    return pd.DataFrame(filas)


def hallazgos_por_grupo(lista) -> pd.DataFrame:
    """Cuántos incumplimientos y advertencias son de geometría y cuántos de operación."""
    grupos = ("Geometría INVIAS", "Geometría y señalización", "Operación", "Parámetros de cálculo")
    return pd.DataFrame([{"Grupo": g, **{e: sum(h.grupo == g and h.estado == e for h in lista)
                                         for e in ("No cumple", "Advertencia", "Cumple")}}
                         for g in grupos if any(h.grupo == g for h in lista)])


def hallazgos(lista) -> pd.DataFrame:
    return pd.DataFrame(
        [{"Resultado": h.estado, "Lugar": h.lugar, "Tema": h.tema, "Detalle": h.detalle,
          "Fuente": h.fuente} for h in lista],
        columns=["Resultado", "Lugar", "Tema", "Detalle", "Fuente"],
    )
