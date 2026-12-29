"""Diagnóstico normativo de la geometría, la señalización y el plan semafórico.

Los umbrales están en normativa.json con su fuente y numeral.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from itertools import combinations, product
from pathlib import Path

import numpy as np

from .codificacion import (
    BICI,
    BRT,
    CODIGOS_PEATONALES,
    DERECHA,
    DIRECTO,
    GIRO_U,
    IZQUIERDA,
    MIXTO,
    NOMBRE_ACCESO,
    NOMBRE_TIPO,
    clase_giro,
    codigo_flujo,
    destino,
    giros_de,
    orden_giro,
)
from .conflictos import PERMITIDO
from .demanda import asignar_demanda
from .entretiempos import (
    cubre_cebra,
    despeje_peatonal,
    isla_en_cebra,
    largos_de_tramos,
    verde_minimo_peatonal,
)
from .geometria import Geometria, recortar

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


def carriles_compartidos(geo: Geometria, norma: Normativa) -> dict[tuple[str, int], list[str]]:
    """Carriles que reúnen demasiados movimientos, con los códigos de cada uno."""
    lista, maximo = {}, int(norma.valor("carril_compartido"))
    for a, acc in geo.inter.accesos.items():
        for i, c in enumerate(acc.carriles):
            giros = [g for g in giros_de(a) if g in c.giros and clase_giro(a, g) != GIRO_U]
            if len(giros) > maximo:
                lista[a, i] = [codigo_flujo(a, g, c.tipo) for g in giros]
    return lista


def aviso_compartidos(lista: dict[tuple[str, int], list[str]]) -> str:
    """Una sola advertencia para todos los carriles de `carriles_compartidos`."""
    if not lista:
        return ""
    cuales = "; ".join(f"{a}{i + 1}, con {', '.join(m)}" for (a, i), m in lista.items())
    return (f"Demasiados movimientos en un solo carril: {cuales}. El que espera para girar detiene a "
            "los demás y todos reciben el mismo verde. Agregue carriles y separe al menos la "
            "izquierda, el directo y la derecha.")


def diagnosticar_geometria(geo: Geometria, puntos, norma: Normativa) -> list[Hallazgo]:
    h: list[Hallazgo] = []

    def revisar(ok, lugar, tema, detalle, clave, si_falla=INCUMPLE):
        h.append(Hallazgo(CUMPLE if ok else si_falla, lugar, tema, detalle, norma.cita(clave)))

    v = norma.valor
    for a in geo.accesos:
        acc, lugar = geo.inter.accesos[a], f"Acceso {NOMBRE_ACCESO[a]}"
        cebra = acc.cebra
        if acc.carriles and not geo.inter.sin_semaforo(a):
            # Dos caras y una más por cada carril que pase de dos.
            # Los carriles BRT y bici llevan semáforo propio (Manual 4.7.1 y 6.2.6).
            carriles = sum(c.tipo == MIXTO for c in acc.carriles)
            caras = max(int(v("caras_minimas")), carriles)
            revisar(
                acc.caras_semaforo >= caras, lugar, "Caras de semáforo",
                f"Tiene {acc.caras_semaforo}; mínimo {caras} para {carriles} "
                f"{'carril' if carriles == 1 else 'carriles'}.", "caras_minimas",
            )
            rapida = acc.velocidad > v("linea_detencion_velocidad")
            clave = "linea_detencion_min_rapida" if rapida else "linea_detencion_min"
            revisar(
                v(clave) <= acc.ancho_linea_detencion <= v("linea_detencion_max"),
                lugar, "Línea de detención",
                f"Ancho de {acc.ancho_linea_detencion:.2f} m; entre {v(clave):.2f} y "
                f"{v('linea_detencion_max'):.2f} m.", clave,
            )
            if cebra.existe and not geo.anillo:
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
            if geo.inter.complejo:
                h += _carriles(geo, a, lugar)
            continue
        minimo = ancho_minimo_cebra(norma, cebra.volumen)
        revisar(
            cebra.ancho >= minimo, lugar, "Ancho de cebra",
            f"{cebra.ancho:.2f} m; mínimo {minimo:.2f} m para {cebra.volumen:.0f} peatones/h"
            + (", como exige el Manual 2024 en 3.18.5.1 (pág. 336) y en la tabla 6-2 (pág. 527). El "
               "1,20 m de la figura 3-45 es la distancia entre la línea de detención y la cebra."
               if cebra.ancho < minimo else "."),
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
    if inter.complejo:
        h += _semaforos(geo, norma)
        for (a, i), m in carriles_compartidos(geo, norma).items():
            h.append(Hallazgo(ADVERTENCIA, f"Acceso {NOMBRE_ACCESO[a]}", "Carril compartido",
                              aviso_compartidos({(a, i): m}), norma.cita("carril_compartido")))
        h += _nucleo(geo, puntos, norma)
        if geo.anillo:
            h += _glorieta(geo, puntos, norma)
        h += _tipos_de_carril(geo, norma) + _demanda_sin_carril(geo) + _islas(geo, norma)
    h += _parametros(inter.parametros, norma)
    return h


def _semaforos(geo: Geometria, norma: Normativa) -> list[Hallazgo]:
    """Un solo hallazgo con los accesos cuyos postes quedan muy cerca de la línea de detención."""
    minimo = norma.valor("poste_a_detencion")
    cerca = [f"{a} ({acc.avance_semaforo:.1f} m)" for a, acc in geo.inter.accesos.items()
             if acc.carriles and acc.caras_semaforo and not geo.inter.sin_semaforo(a)
             and acc.avance_semaforo < minimo - 1e-9]
    if not cerca:
        return []
    return [Hallazgo(
        ADVERTENCIA, "Intersección", "Poste del semáforo",
        f"Distancia de la línea de detención al semáforo, por acceso: {', '.join(cerca)}. El Manual pide el "
        f"poste a {minimo:.0f} m o más, después de la línea, para que el conductor vea la señal. Cámbielo en el "
        "elemento Semáforos de cada acceso; no altera los entretiempos.", norma.cita("poste_a_detencion"))]


def _nucleo(geo: Geometria, puntos, norma: Normativa) -> list[Hallazgo]:
    """Los puntos de conflicto quedan dentro del núcleo, y este no se alarga por ángulos cerrados."""
    # Un carril puede nacer antes de la línea de detención: esa divergencia queda en su acceso.
    en_acceso = sum(p.en_acceso for p in puntos)
    fuera = [p for p in puntos if not p.en_acceso and not geo.en_nucleo((p.x, p.y))]
    nombres = ", ".join(dict.fromkeys(f"{p.a} con {p.b}" for p in fuera))
    h = [Hallazgo(
        INCUMPLE if fuera else CUMPLE, "Intersección", "Núcleo",
        f"Hay {len(fuera)} puntos de conflicto fuera del núcleo: {nombres}." if fuera else
        f"Los {len(puntos) - en_acceso} puntos de conflicto y las cebras están dentro del núcleo, que termina en "
        "las líneas de detención."
        + (f" Hay {en_acceso} más donde nace un carril, sobre la calzada de su acceso." if en_acceso else ""),
        norma.cita("nucleo_radio"))]
    limite = norma.valor("nucleo_radio")
    for a, g in geo.accesos.items():
        if g.esquina > limite and not geo.anillo:
            h.append(Hallazgo(
                ADVERTENCIA, f"Acceso {NOMBRE_ACCESO[a]}", "Acceso muy cerrado",
                f"Su calzada se separa de la vecina a {g.esquina:.1f} m del centro, más de "
                f"{limite:.0f} m, y la cebra no puede ir antes. Abra el ángulo o reduzca los anchos.",
                norma.cita("nucleo_radio")))
    return h


def _glorieta(geo: Geometria, puntos, norma: Normativa) -> list[Hallazgo]:
    """Cebras, carriles y entradas sin semáforo de una glorieta."""
    h, inter, lejos = [], geo.inter, norma.valor("cebra_glorieta")
    for a, acc in inter.accesos.items():
        lugar, g = f"Acceso {NOMBRE_ACCESO[a]}", geo.accesos[a]
        if g.cebra_ini is not None:
            d = g.cebra_ini - g.esquina
            h.append(Hallazgo(
                CUMPLE if d >= lejos - 0.01 else ADVERTENCIA, lugar, "Cebra en la glorieta",
                f"A {d:.1f} m del anillo; se recomiendan {lejos:.0f} m o más, para que el peatón no cruce "
                "donde los vehículos entran y salen.", norma.cita("cebra_glorieta")))
        entran = sum(c.tipo != BICI for c in acc.carriles)
        if entran > len(geo.anillo.radios):
            h.append(Hallazgo(
                ADVERTENCIA, lugar, "Carriles del anillo",
                f"Entran {entran} carriles y el anillo tiene {len(geo.anillo.radios)}: al menos dos se unen "
                "al entrar.", norma.cita("anillo")))
        cruzan = dict.fromkeys(
            f"{p.a} ({p.tray_a.clave}) y {p.b} ({p.tray_b.clave})" for p in puntos
            if p.tipo in ("cruce", "convergencia") and p.tray_a.acceso == p.tray_b.acceso == a
            and p.tray_a.tipo == p.tray_b.tipo and inter.glorieta.modo != "per_lane")
        if cruzan:
            h.append(Hallazgo(
                INCUMPLE, lugar, "Asignación de carriles en la glorieta",
                f"Reciben el mismo verde y sus recorridos se cruzan o se unen: {'; '.join(cruzan)}. Deje la "
                "izquierda en el carril interior y la derecha en el exterior.", norma.cita("anillo")))
        if inter.sin_semaforo(a) and acc.carriles:
            h.append(Hallazgo(
                ADVERTENCIA, lugar, "Entrada sin semáforo",
                "Cede el paso a quien circula por el anillo y al peatón. Requiere la señal SR-02 y su "
                "demarcación. Su capacidad se estima con el HCM y no depende del ciclo.",
                norma.cita("ceda_glorieta")))
    return h


def _tipos_de_carril(geo: Geometria, norma: Normativa) -> list[Hallazgo]:
    """Carriles BRT y bici: ancho, continuidad al salir y semáforo propio."""
    h, inter = [], geo.inter
    for a, acc in inter.accesos.items():
        lugar = f"Acceso {NOMBRE_ACCESO[a]}"
        for tipo, clave in ((BRT, "ancho_carril_brt"), (BICI, "ancho_carril_bici")):
            carriles = [("entrada", c) for c in acc.carriles] + [
                ("salida", c) for c in acc.lista_salidas()]
            anchos = [(s, c.ancho) for s, c in carriles if c.tipo == tipo]
            minimo = norma.valor(clave)
            for sentido, ancho in anchos:
                ok = ancho >= minimo - 1e-9
                h.append(Hallazgo(
                    CUMPLE if ok else ADVERTENCIA, lugar, f"Ancho de carril {NOMBRE_TIPO[tipo]}",
                    f"{ancho:.2f} m ({sentido}); se recomiendan {minimo:.2f} m o más.",
                    norma.cita(clave),
                ))
            mezclados = [t for t in geo.trayectorias
                         if t.acceso == a and t.tipo == tipo and t.tipo_salida != tipo]
            for cod, salida in dict.fromkeys((t.codigo, t.salida) for t in mezclados):
                h.append(Hallazgo(
                    ADVERTENCIA, lugar, "Continuidad del carril exclusivo",
                    f"El movimiento {cod} sale por un carril mixto del acceso "
                    f"{NOMBRE_ACCESO[salida]}, que no tiene carril {NOMBRE_TIPO[tipo]} de salida.",
                    norma.cita("continuidad_carril"),
                ))
            llegan = any(t.salida == a and t.tipo == tipo for t in geo.trayectorias)
            if not llegan and any(s == "salida" for s, _ in anchos):
                h.append(Hallazgo(
                    ADVERTENCIA, lugar, "Continuidad del carril exclusivo",
                    f"Su carril {NOMBRE_TIPO[tipo]} de salida no recibe ningún movimiento {NOMBRE_TIPO[tipo]}.",
                    norma.cita("continuidad_carril")))
        if any(c.tipo == BICI for c in acc.carriles):
            h.append(Hallazgo(
                ADVERTENCIA, lugar, "Semáforo para ciclistas",
                "El carril bici tiene grupo semafórico propio. Requiere semáforo para ciclistas de "
                "tres módulos si recibe indicaciones distintas a las de los demás usuarios.",
                norma.cita("semaforo_bici"),
            ))
    return h


def _demanda_sin_carril(geo: Geometria) -> list[Hallazgo]:
    h = []
    for d in asignar_demanda(geo.inter):
        if d.carril == d.origen or not d.volumen.total:
            continue
        lugar, cod = f"Acceso {NOMBRE_ACCESO[d.acceso]}", codigo_flujo(d.acceso, d.giro, d.origen)
        if d.carril is None:
            h.append(Hallazgo(
                INCUMPLE, lugar, "Demanda sin carril",
                f"El movimiento {cod} tiene {d.volumen.total:.0f} por hora y ningún carril lo "
                "permite. Ese volumen no entra en el cálculo.",
            ))
        else:
            h.append(Hallazgo(
                ADVERTENCIA, lugar, "Demanda en carril mixto",
                f"Los {d.volumen.total:.0f} por hora del movimiento {cod} circulan por los "
                f"carriles mixtos, porque no hay carril {NOMBRE_TIPO[d.origen]} para ese "
                "movimiento.",
            ))
    return h


def _islas(geo: Geometria, norma: Normativa) -> list[Hallazgo]:
    """Carriles y trayectorias que invade cada isla, y su efecto sobre las cebras."""
    h = []
    for k, isla in enumerate(geo.islas, 1):
        if not isla.vertices:
            continue
        nombre = isla.nombre or f"{k}"
        lugar = nombre if nombre.startswith(("Separador", "Isla")) else f"Isla {nombre}"
        if not geo.en_la_interseccion((isla.x, isla.y)):
            h.append(Hallazgo(
                INCUMPLE, lugar, "Isla fuera de la intersección",
                "Su centro no está en el núcleo, en una esquina ni en la calzada de un acceso. No "
                "influye en el cálculo; muévala o elimínela.", norma.cita("nucleo_radio")))
        invadidos, pisados = _carriles_invadidos(geo, isla), set()
        for (a, sentido, i), ancho in invadidos.items():
            pisados.add((a, sentido, i))
            h.append(Hallazgo(
                INCUMPLE, lugar, "Isla sobre un carril",
                f"Invade {ancho:.2f} m del carril de {sentido} {a}{i + 1}. Muévala, angóstela o "
                "amplíe el espacio entre calzadas.", norma.cita("isla_trayectoria"),
            ))
        pisan = dict.fromkeys(
            t.codigo for t in geo.trayectorias
            if (t.acceso, "entrada", t.carril) not in pisados
            and (t.salida, "salida", t.carril_salida) not in pisados and _pisa(t, isla.vertices))
        if pisan:
            h.append(Hallazgo(
                INCUMPLE, lugar, "Isla en la trayectoria",
                f"La invaden los movimientos {', '.join(pisan)}, con medio ancho de carril a cada "
                "lado de su línea media.", norma.cita("isla_trayectoria"),
            ))
        if isla.acceso in geo.accesos:
            g = geo.accesos[isla.acceso]
            t = np.array(isla.vertices) @ g.u
            fuera = t.max() > g.lejos + 0.01
            detalle = (f"Va de {t.min() - g.esquina:.1f} a {t.max() - g.esquina:.1f} m del borde del "
                       f"cruce, a {isla.lateral:.2f} m del eje.")
            if fuera:
                detalle += f" Se sale del acceso, que termina a {g.lejos - g.esquina:.1f} m."
            if fuera or not (invadidos or pisan):
                h.append(Hallazgo(
                    ADVERTENCIA if fuera else CUMPLE, lugar, "Ubicación en el acceso",
                    detalle + ("" if invadidos or pisan else " No invade carriles."),
                    norma.cita("isla_trayectoria"),
                ))
        for a in geo.accesos:
            h += _isla_en_cebra(geo, norma, a, isla, lugar)
    return h


def _isla_en_cebra(geo: Geometria, norma: Normativa, a: str, isla, lugar: str) -> list[Hallazgo]:
    h, donde, minimo = [], f"la cebra del acceso {NOMBRE_ACCESO[a]}", norma.valor("refugio_ancho")
    for i, f in isla_en_cebra(geo, a, isla):
        if isla.clase == "separator":
            h.append(Hallazgo(
                INCUMPLE, lugar, "Separador sobre la cebra",
                f"El separador obstruye {donde}. Córtelo o conviértalo en refugio.",
                norma.cita("isla_trayectoria"),
            ))
            continue
        ancho, completa = f - i >= minimo - 1e-6, cubre_cebra(geo, a, isla)
        detalle = f"Ocupa {f - i:.2f} m de {donde}; mínimo {minimo:.2f} m."
        if not completa:
            detalle += " No llega de un borde al otro de la cebra."
        if ancho and completa:
            tramos = " y ".join(f"{x:.1f}" for x in largos_de_tramos(geo, a))
            detalle += (f" El cruce queda en tramos de {tramos} m, con verde mínimo de "
                        f"{verde_minimo_peatonal(geo, a)} s y despeje de {despeje_peatonal(geo, a)} s.")
        else:
            detalle += " Se calcula el cruce como si no hubiera refugio."
        h.append(Hallazgo(CUMPLE if ancho and completa else INCUMPLE, lugar, "Refugio peatonal",
                          detalle, norma.cita("refugio_ancho")))
    return h


def _carriles_invadidos(geo: Geometria, isla) -> dict[tuple[str, str, int], float]:
    """Ancho invadido de cada carril, desde el borde del cruce hasta el final del acceso."""
    invadidos = {}
    vertices = np.array(isla.vertices, dtype=float)
    for a, g in geo.accesos.items():
        locales = np.stack([vertices @ g.u, vertices @ g.r], -1)
        for sentido, carriles in (("entrada", g.carriles), ("salida", g.salidas)):
            for i, (d, w) in enumerate(carriles):
                parte = recortar(locales, g.esquina, g.lejos, d - w / 2, d + w / 2)
                if len(parte) and np.ptp(parte[:, 1]) > 0.05 and np.ptp(parte[:, 0]) > 0.05:
                    invadidos[a, sentido, i] = float(np.ptp(parte[:, 1]))
    return invadidos


def _pisa(t, vertices) -> bool:
    """La franja de medio carril a cada lado de la línea media toca el polígono."""
    s = np.arange(0, t.s[-1], 0.25)
    p, v = t.en(s), np.array(vertices, dtype=float)
    q, w = v, np.roll(v, -1, axis=0) - v
    d = p[:, None] - q[None]
    largo = np.maximum((w**2).sum(1), 1e-12)
    k = np.clip((d * w).sum(-1) / largo, 0, 1)
    if np.linalg.norm(d - k[..., None] * w, axis=-1).min() < t.ancho / 2 - 0.05:
        return True
    # Punto dentro del polígono, por conteo de cortes con una horizontal.
    y0, y1 = q[:, 1], q[:, 1] + w[:, 1]
    cruza = (y0 > p[:, 1:]) != (y1 > p[:, 1:])
    with np.errstate(divide="ignore", invalid="ignore"):
        x = q[:, 0] + (p[:, 1:] - y0) * w[:, 0] / w[:, 1]
    return bool(((cruza & (p[:, :1] < x)).sum(1) % 2).any())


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
    cruzados = False
    for tipo in (MIXTO, BRT, BICI):
        # El destino más a la izquierda debe salir del carril más cercano al separador.
        orden = [[orden_giro(a, g) for g in c.giros if clase_giro(a, g) != GIRO_U]
                 for c in acc.carriles if c.tipo == tipo]
        orden = [o for o in orden if o]
        cruzados |= any(max(o1) > min(o2) for o1, o2 in zip(orden, orden[1:]))
    if cruzados:
        h.append(Hallazgo(
            INCUMPLE, lugar, "Asignación de carriles",
            "Hay trayectorias que se cruzan dentro del mismo acceso; revise los giros por carril.",
        ))
    giros = [g for clase in (DIRECTO, IZQUIERDA, DERECHA) for g in giros_de(a)
             if clase_giro(a, g) == clase]
    for giro, tipo in product(giros, (MIXTO, BRT, BICI)):
        usados = [t for t in geo.trayectorias
                  if (t.acceso, t.giro, t.tipo) == (a, giro, tipo)]
        salidas = geo.inter.accesos[usados[0].salida].salidas_para(tipo) if usados else []
        if len(usados) > len(salidas):
            h.append(Hallazgo(
                INCUMPLE, lugar, "Carriles de salida",
                f"El movimiento {codigo_flujo(a, giro, tipo)} entra por {len(usados)} carriles y "
                f"la salida tiene {len(salidas)}.",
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
            if not (a.semaforo and b.semaforo):
                continue
            if datos.glorieta and b.peatonal:
                h.append(Hallazgo(
                    ADVERTENCIA, f"Fase {k}", "Salida del anillo junto con peatones",
                    f"{a.nombre} sale de la glorieta por la cebra {b.nombre} durante el verde peatonal y le "
                    "cede el paso. Se admite porque sale por un solo carril.",
                    norma.cita("salida_dos_carriles")))
                continue
            if BICI in (a.tipo, b.tipo) and a.acceso == b.acceso:
                if a.tipo == BICI:
                    a, b = b, a
                h.append(Hallazgo(
                    ADVERTENCIA, f"Fase {k}", "Derecha junto con bicicletas",
                    f"{a.nombre} cruza la senda de {b.nombre} y le cede el paso. El Manual pide "
                    "demarcar esa senda en color.", norma.cita("senda_bici"),
                ))
            elif not b.peatonal:
                h.append(Hallazgo(
                    INCUMPLE, f"Fase {k}", "Izquierda sin flecha propia",
                    f"{a.nombre} y {b.nombre} avanzan a la vez y la izquierda cede el paso. En "
                    "vías de doble sentido solo se gira a la izquierda con flecha verde.",
                    norma.cita("flecha_izquierda"),
                ))
            elif any(
                clase_giro(a.acceso, g) == IZQUIERDA
                and destino(a.acceso, g) == CODIGOS_PEATONALES[b.codigos[0]]
                for g in a.giros
            ):
                h.append(Hallazgo(
                    ADVERTENCIA, f"Fase {k}", "Izquierda junto con peatones",
                    f"{a.nombre} gira sobre la cebra {b.nombre} durante el verde peatonal. El "
                    "Manual describe la fase combinada solo para el giro a la derecha.",
                    norma.cita("izquierda_con_peatones"),
                ))
    return h


def diagnosticar_plan(
    plan, datos, resultados, norma: Normativa, fallas, largos=None
) -> list[Hallazgo]:
    """`largos` es la longitud de cada carril de entrada, si se conoce, para compararla con la cola."""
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
        largo = largos and largos[r.carril.acceso, r.carril.indice]
        if largo and r.cola > largo:
            h.append(Hallazgo(
                ADVERTENCIA, f"Carril {r.carril.acceso}{r.carril.indice + 1}", "Longitud de cola",
                f"La cola llega a {r.cola:.0f} m y el carril mide {largo:.0f} m.",
            ))
    h += [Hallazgo(ADVERTENCIA, "Plan", "Programación", p) for p in plan.problemas]
    return h
