"""Diagnóstico normativo de la geometría, la señalización y el plan semafórico.

Los umbrales están en normativa.json con su fuente y numeral.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from .codificacion import (
    CODIGOS_PEATONALES,
    DERECHA,
    DIRECTO,
    IZQUIERDA,
    NOMBRE_ACCESO,
    codigo,
    destino,
)
from .conflictos import PERMITIDO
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
        nota = "" if r["fuente"] == "manual" else " (el Manual 2024 no fija este valor)"
        return f"{self.fuentes[r['fuente']]}, {r['numeral']}{nota}"


def ancho_minimo_cebra(norma: Normativa, peatones: float) -> float:
    """2 m, más 0,5 m por cada 250 peatones/h por encima de 500, hasta 10 m."""
    v = norma.valor
    exceso = max(0.0, peatones - v("ancho_cebra_flujo"))
    pasos = math.ceil(exceso / v("ancho_cebra_paso") - 1e-9)
    return min(v("ancho_cebra_max"), v("ancho_cebra") + pasos * v("ancho_cebra_aumento"))


def ubicacion_sp23(norma: Normativa, velocidad: float) -> float:
    """Distancia recomendada entre la señal SP-23 y la intersección, según la velocidad."""
    tabla = norma.reglas["sp23_ubicacion"]["valor"]
    return next((d for limite, d in tabla if velocidad <= limite), tabla[-1][1])


def diagnosticar_geometria(geo: Geometria, norma: Normativa) -> list[Hallazgo]:
    h: list[Hallazgo] = []

    def revisar(ok, lugar, tema, detalle, clave, si_falla=INCUMPLE):
        h.append(Hallazgo(CUMPLE if ok else si_falla, lugar, tema, detalle, norma.cita(clave)))

    v = norma.valor
    for a in geo.accesos:
        acc, lugar = geo.inter.accesos[a], f"Acceso {NOMBRE_ACCESO[a]}"
        cebra = acc.cebra
        if acc.carriles:
            # Dos caras y una más por cada carril que pase de dos.
            caras = max(int(v("caras_minimas")), len(acc.carriles))
            revisar(
                acc.caras_semaforo >= caras, lugar, "Caras de semáforo",
                f"Tiene {acc.caras_semaforo}; mínimo {caras} para {len(acc.carriles)} "
                f"{'carril' if len(acc.carriles) == 1 else 'carriles'}.", "caras_minimas",
            )
            rapida = acc.velocidad > v("linea_detencion_velocidad")
            clave = "linea_detencion_min_rapida" if rapida else "linea_detencion_min"
            revisar(
                v(clave) <= acc.ancho_linea_detencion <= v("linea_detencion_max"),
                lugar, "Línea de detención",
                f"Ancho de {acc.ancho_linea_detencion:.2f} m; entre {v(clave):.2f} y "
                f"{v('linea_detencion_max'):.2f} m.", clave,
            )
            if cebra.existe:
                hasta_anden = cebra.retranqueo + cebra.ancho + acc.distancia_detencion
                revisar(
                    v("detencion_anden_min") <= hasta_anden <= v("detencion_anden_max"),
                    lugar, "Línea de detención a borde de la vía que cruza",
                    f"{hasta_anden:.2f} m; entre {v('detencion_anden_min'):.0f} y "
                    f"{v('detencion_anden_max'):.0f} m, nunca más de "
                    f"{v('detencion_anden_limite'):.0f} m.", "detencion_anden_min",
                    INCUMPLE if hasta_anden > v("detencion_anden_limite") else ADVERTENCIA,
                )
            if acc.distancia_sp23 is None:
                rapida = acc.velocidad > v("visibilidad_velocidad")
                clave = "visibilidad_caras_rapida" if rapida else "visibilidad_caras"
                revisar(
                    False, lugar, "Señal SP-23",
                    f"No hay señal. Es necesaria si no se ven al menos dos semáforos desde "
                    f"{v(clave):.0f} m.", clave, ADVERTENCIA,
                )
            else:
                exigida = ubicacion_sp23(norma, acc.velocidad)
                revisar(
                    acc.distancia_sp23 >= exigida, lugar, "Señal SP-23",
                    f"A {acc.distancia_sp23:.0f} m; para {acc.velocidad:.0f} km/h se recomiendan "
                    f"{exigida:.0f} m o más.", "sp23_ubicacion", ADVERTENCIA,
                )
        if not cebra.existe:
            h.append(Hallazgo(ADVERTENCIA, lugar, "Cebra", "El acceso no tiene cruce peatonal."))
            continue
        minimo = ancho_minimo_cebra(norma, cebra.volumen)
        revisar(
            cebra.ancho >= minimo, lugar, "Ancho de cebra",
            f"{cebra.ancho:.2f} m; mínimo {minimo:.2f} m para {cebra.volumen:.0f} peatones/h.",
            "ancho_cebra",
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
    if inter.demarcacion_no_bloquear or inter.senal_sr47:
        # Solo se usa donde la congestión aguas abajo bloquea el cruce, por eso no se exige.
        completa = inter.demarcacion_no_bloquear and inter.senal_sr47
        revisar(
            completa, "Intersección", "No bloquear intersección",
            "Tiene la demarcación y la señal SR-47." if completa else
            "La demarcación y la señal SR-47 deben ir juntas; falta "
            + ("la señal." if inter.demarcacion_no_bloquear else "la demarcación."),
            "no_bloquear",
        )
    h += _parametros(inter.parametros, norma)
    return h


def _parametros(par, norma: Normativa) -> list[Hallazgo]:
    """Supuestos de cálculo menos exigentes que los del Manual."""
    maximos = {
        "v_despeje_directo": "Velocidad de despeje, directo",
        "v_despeje_giro": "Velocidad de despeje, giros",
        "v_despeje_giro_cerrado": "Velocidad de despeje, giros cerrados",
        "v_despeje_bicicleta": "Velocidad de despeje, bicicletas",
        "v_peaton": "Velocidad del peatón",
    }
    minimos = {
        "v_entrada_vehiculo": "Velocidad de entrada",
        "sobrepaso_directo": "Tiempo de paso, directo",
        "sobrepaso_giro": "Tiempo de paso, giros",
        "sobrepaso_bicicleta": "Tiempo de paso, bicicletas",
        "sobrepaso_peaton": "Tiempo de paso, peatones",
        "verde_minimo_peatonal": "Verde mínimo peatonal",
    }
    h = []
    for nombres, signo, limite in ((maximos, 1, "máximo"), (minimos, -1, "mínimo")):
        for clave, nombre in nombres.items():
            usado, norma_v = getattr(par, clave), norma.valor(clave)
            if signo * (usado - norma_v) > 1e-9:
                h.append(Hallazgo(
                    INCUMPLE, "Parámetros", nombre,
                    f"Se usa {usado:g} {norma.reglas[clave]['unidad']}; {limite} {norma_v:g}.",
                    norma.cita(clave),
                ))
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


def _izquierdas(plan, datos, norma: Normativa) -> list[Hallazgo]:
    """Izquierdas que avanzan cediendo el paso, a otro vehículo o a los peatones."""
    h = []
    for k, f in enumerate(plan.fases, 1):
        for i, j in combinations(f.grupos, 2):
            if datos.conflictos[i, j] != PERMITIDO:
                continue
            a, b = datos.grupos[i], datos.grupos[j]
            if a.peatonal:
                a, b = b, a
            if not b.peatonal:
                h.append(Hallazgo(
                    INCUMPLE, f"Fase {k}", "Izquierda sin flecha propia",
                    f"{a.nombre} y {b.nombre} avanzan a la vez y la izquierda cede el paso. En "
                    "vías de doble sentido solo se gira a la izquierda con flecha verde.",
                    norma.cita("flecha_izquierda"),
                ))
            elif (
                codigo(a.acceso, IZQUIERDA) in a.codigos
                and destino(a.acceso, IZQUIERDA) == CODIGOS_PEATONALES[b.codigos[0]]
            ):
                h.append(Hallazgo(
                    ADVERTENCIA, f"Fase {k}", "Izquierda junto con peatones",
                    f"{a.nombre} gira sobre la cebra {b.nombre} durante el verde peatonal. El "
                    "Manual describe la fase combinada solo para el giro a la derecha.",
                    norma.cita("izquierda_con_peatones"),
                ))
    return h


def diagnosticar_plan(plan, datos, resultados, norma: Normativa, fallas) -> list[Hallazgo]:
    h, v = [], norma.valor
    c = plan.ciclo
    detalle = f"{c:.0f} s; se recomienda entre {v('ciclo_min'):.0f} y {v('ciclo_max'):.0f} s."
    if c > v("ciclo_limite"):
        detalle += (f" Por encima de {v('ciclo_limite'):.0f} s se requiere el análisis de un "
                    "profesional idóneo y la validación de la Autoridad de Tránsito.")
    elif c > v("ciclo_max"):
        detalle += " Un ciclo mayor es para casos muy particulares y periodos cortos."
    h.append(Hallazgo(
        CUMPLE if v("ciclo_min") <= c <= v("ciclo_max") else ADVERTENCIA,
        "Plan", "Duración del ciclo", detalle, norma.cita("ciclo_max"),
    ))
    h += _izquierdas(plan, datos, norma)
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
        h += [Hallazgo(INCUMPLE, "Plan", "Seguridad del plan", f, norma.cita("tiempo_seguridad"))
              for f in fallas]
    else:
        h.append(Hallazgo(
            CUMPLE, "Plan", "Seguridad del plan",
            "Todos los pares en conflicto respetan su entretiempo y los verdes mínimos.",
            norma.cita("tiempo_seguridad"),
        ))
    for r in resultados:
        if r.carril.flujo and r.saturacion > datos.par.saturacion_objetivo:
            h.append(Hallazgo(
                INCUMPLE if r.saturacion > 1 else ADVERTENCIA,
                f"Carril {r.carril.acceso}{r.carril.indice + 1}", "Capacidad",
                f"Grado de saturación {r.saturacion:.2f}; "
                f"objetivo {datos.par.saturacion_objetivo:.2f}.", norma.cita("saturacion"),
            ))
    h += [Hallazgo(ADVERTENCIA, "Plan", "Programación", p) for p in plan.problemas]
    return h
