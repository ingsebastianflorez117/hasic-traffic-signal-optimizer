"""Diagnóstico normativo de la geometría, la señalización y el plan semafórico.

Los umbrales están en normativa.json con su fuente y numeral.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .codificacion import DERECHA, DIRECTO, IZQUIERDA, NOMBRE_ACCESO, codigo
from .geometria import Geometria

RUTA = Path(__file__).resolve().parent / "normativa.json"
CUMPLE, ADVERTENCIA, INCUMPLE = "Cumple", "Advertencia", "No cumple"


@dataclass
class Hallazgo:
    estado: str
    lugar: str
    tema: str
    detalle: str
    fuente: str = ""


class Normativa:
    def __init__(self, ruta=RUTA):
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        self.fuentes, self.reglas = datos["fuentes"], datos["reglas"]

    def valor(self, clave: str) -> float:
        return self.reglas[clave]["valor"]

    def cita(self, clave: str) -> str:
        r = self.reglas[clave]
        nota = "" if r["verificado"] else " [por contrastar con el Manual 2024]"
        return f"{self.fuentes[r['fuente']]}, {r['numeral']}{nota}"


def diagnosticar_geometria(geo: Geometria, norma: Normativa) -> list[Hallazgo]:
    h: list[Hallazgo] = []

    def revisar(ok, lugar, tema, detalle, clave, si_falla=INCUMPLE):
        h.append(Hallazgo(CUMPLE if ok else si_falla, lugar, tema, detalle, norma.cita(clave)))

    v = norma.valor
    for a in geo.accesos:
        acc, lugar = geo.inter.accesos[a], f"Acceso {NOMBRE_ACCESO[a]}"
        cebra = acc.cebra
        if acc.carriles:
            revisar(
                acc.caras_semaforo >= v("caras_minimas"), lugar, "Caras de semáforo",
                f"Tiene {acc.caras_semaforo}; mínimo {v('caras_minimas'):.0f}.",
                "caras_minimas",
            )
            revisar(
                v("linea_detencion_min") <= acc.ancho_linea_detencion <= v("linea_detencion_max"),
                lugar, "Línea de detención",
                f"Ancho de {acc.ancho_linea_detencion:.2f} m; entre "
                f"{v('linea_detencion_min'):.2f} y {v('linea_detencion_max'):.2f} m.",
                "linea_detencion_min",
            )
            exigida = v("sp23_baja" if acc.velocidad < v("sp23_velocidad") else "sp23_alta")
            if acc.distancia_sp23 is None:
                revisar(False, lugar, "Señal SP-23", "No hay señal de proximidad de semáforo.",
                        "sp23_baja", ADVERTENCIA)
            else:
                revisar(
                    acc.distancia_sp23 >= exigida, lugar, "Señal SP-23",
                    f"A {acc.distancia_sp23:.0f} m; para {acc.velocidad:.0f} km/h se indican "
                    f"{exigida:.0f} m.", "sp23_baja", ADVERTENCIA,
                )
        if not cebra.existe:
            h.append(Hallazgo(ADVERTENCIA, lugar, "Cebra", "El acceso no tiene cruce peatonal."))
            continue
        revisar(
            cebra.ancho >= v("ancho_cebra"), lugar, "Ancho de cebra",
            f"{cebra.ancho:.2f} m; mínimo {v('ancho_cebra'):.2f} m.", "ancho_cebra",
        )
        if acc.carriles:
            revisar(
                acc.distancia_detencion >= v("distancia_detencion_cebra") - 1e-9,
                lugar, "Distancia línea de detención a cebra",
                f"{acc.distancia_detencion:.2f} m; mínimo {v('distancia_detencion_cebra'):.2f} m.",
                "distancia_detencion_cebra",
            )
        revisar(
            cebra.caras_peatonales >= v("caras_peatonales"), lugar, "Semáforo peatonal",
            f"Caras peatonales: {cebra.caras_peatonales}; se espera una en cada extremo.",
            "caras_peatonales",
        )
        if cebra.refugio:
            revisar(
                acc.separador >= v("refugio_ancho"), lugar, "Refugio peatonal",
                f"Separador de {acc.separador:.2f} m; mínimo {v('refugio_ancho'):.2f} m.",
                "refugio_ancho",
            )
        medida = geo.accesos[a].longitud_cebra
        if cebra.longitud and abs(cebra.longitud - medida) > 0.15 * medida:
            h.append(Hallazgo(
                ADVERTENCIA, lugar, "Longitud de cruce",
                f"Se ingresaron {cebra.longitud:.1f} m y el dibujo mide {medida:.1f} m.",
            ))
        h += _carriles(geo, a, lugar)
    inter = geo.inter
    revisar(
        inter.demarcacion_no_bloquear, "Intersección", "Demarcación No Bloquear Cruce",
        "Demarcada." if inter.demarcacion_no_bloquear else "Se recomienda demarcarla.",
        "no_bloquear", ADVERTENCIA,
    )
    revisar(
        inter.senal_sr47, "Intersección", "Señal SR-47",
        "Instalada." if inter.senal_sr47 else "Se recomienda junto con la demarcación.",
        "no_bloquear", ADVERTENCIA,
    )
    return h


def _carriles(geo: Geometria, a: str, lugar: str) -> list[Hallazgo]:
    """Coherencia de la asignación de carriles (criterio de ingeniería, no del Manual)."""
    h, acc = [], geo.inter.accesos[a]
    puesto = {IZQUIERDA: 0, DIRECTO: 1, DERECHA: 2}
    orden = [[puesto[g] for g in c.giros if g in puesto] for c in acc.carriles]
    orden = [o for o in orden if o]
    if any(max(o1) > min(o2) for o1, o2 in zip(orden, orden[1:])):
        h.append(Hallazgo(
            INCUMPLE, lugar, "Asignación de carriles",
            "Hay trayectorias que se cruzan dentro del mismo acceso; revise los giros por carril.",
        ))
    for giro in (DIRECTO, IZQUIERDA, DERECHA):
        usados = [t for t in geo.trayectorias if t.acceso == a and t.giro == giro]
        if usados and len(usados) > len(geo.accesos[usados[0].salida].salidas):
            h.append(Hallazgo(
                INCUMPLE, lugar, "Carriles de salida",
                f"El movimiento {codigo(a, giro)} entra por {len(usados)} carriles y la salida "
                f"tiene {len(geo.accesos[usados[0].salida].salidas)}.",
            ))
    return h


def diagnosticar_plan(plan, datos, resultados, norma: Normativa, fallas) -> list[Hallazgo]:
    h, v = [], norma.valor
    c = plan.ciclo
    if c > v("ciclo_max") or c < v("ciclo_min"):
        estado = INCUMPLE
    else:
        estado = CUMPLE if c <= v("ciclo_deseable") else ADVERTENCIA
    h.append(Hallazgo(
        estado, "Plan", "Duración del ciclo",
        f"{c:.0f} s; entre {v('ciclo_min'):.0f} y {v('ciclo_max'):.0f} s, "
        f"preferible hasta {v('ciclo_deseable'):.0f} s.", norma.cita("ciclo_max"),
    ))
    for k, f in enumerate(plan.fases, 1):
        if any(not datos.grupos[g].peatonal for g in f.grupos) and f.amarillo:
            ok = v("amarillo_min") <= f.amarillo <= v("amarillo_max")
            if not ok:
                h.append(Hallazgo(
                    INCUMPLE, f"Fase {k}", "Amarillo",
                    f"{f.amarillo:.0f} s; entre {v('amarillo_min'):.0f} y "
                    f"{v('amarillo_max'):.0f} s.", norma.cita("amarillo_min"),
                ))
    if fallas:
        h += [Hallazgo(INCUMPLE, "Plan", "Seguridad del plan", f, norma.fuentes["rilsa"] + ", 2.5 y 2.7")
              for f in fallas]
    else:
        h.append(Hallazgo(
            CUMPLE, "Plan", "Seguridad del plan",
            "Todos los pares en conflicto respetan su entretiempo y los verdes mínimos.",
            norma.fuentes["rilsa"] + ", 2.5 y 2.7",
        ))
    for r in resultados:
        if r.carril.flujo and r.saturacion > datos.par.saturacion_objetivo:
            h.append(Hallazgo(
                INCUMPLE if r.saturacion > 1 else ADVERTENCIA,
                f"Carril {r.carril.acceso}{r.carril.indice + 1}", "Capacidad",
                f"Grado de saturación {r.saturacion:.2f}; "
                f"objetivo {datos.par.saturacion_objetivo:.2f}.", norma.fuentes["rilsa"] + ", 2.6",
            ))
    h += [Hallazgo(ADVERTENCIA, "Plan", "Programación", p) for p in plan.problemas]
    return h
