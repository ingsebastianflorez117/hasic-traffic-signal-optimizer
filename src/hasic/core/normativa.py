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
    ENTRADA,
    GIRO_U,
    IZQUIERDA,
    MIXTO,
    NOMBRE_ACCESO,
    NOMBRE_TIPO,
    SALIDA,
    clase_giro,
    codigo_flujo,
    destino,
    giros_de,
    orden_giro,
)
from .conflictos import PERMITIDO, formar_grupos
from .demanda import asignar_demanda, secciones_del_anillo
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
GEOMETRIA_INVIAS = "Geometría INVIAS"
TEMAS_OPERATIVOS = ("Bloqueo del anillo por cola", "Cebra en la glorieta", "Capacidad de entrecruzamiento",
                    "Entrada sin semáforo", "Control sin semáforos", "Bicicletas mezcladas con el tráfico")


@dataclass
class Hallazgo:
    estado: str
    lugar: str
    tema: str
    detalle: str
    fuente: str = ""

    @property
    def grupo(self) -> str:
        """Separa lo que incumple la geometría de lo que depende de la operación."""
        if "INVIAS" in self.fuente and "Capacidad" not in self.tema and "Bicicletas" not in self.tema:
            return GEOMETRIA_INVIAS
        if self.lugar == "Parámetros":
            return "Parámetros de cálculo"
        operativo = self.lugar == "Plan" or self.lugar.startswith("Carril ") or self.tema in TEMAS_OPERATIVOS
        return "Operación" if operativo else "Geometría y señalización"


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
        if not geo.inter.sin_semaforo(a):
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
        h += _cruces_y_canales(geo, puntos, norma)
        h += _tipos_de_carril(geo, norma) + _demanda_sin_carril(geo) + _islas(geo, norma)
    if not all(map(inter.sin_semaforo, geo.accesos)):  # sin semáforos no hay entretiempos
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
    """Medidas, cebras, carriles, bicicletas y entradas sin semáforo de una glorieta."""
    h, inter = _medidas_glorieta(geo, norma), geo.inter
    mini = inter.glorieta.clase == "mini"
    clave = "cebra_miniglorieta" if mini else "cebra_glorieta"
    lejos = norma.valor(clave)
    for a, acc in inter.accesos.items():
        lugar, g = f"Acceso {NOMBRE_ACCESO[a]}", geo.accesos[a]
        if g.cebra_ini is not None:
            d, largo = g.cebra_ini - g.esquina, norma.valor("vehiculo_en_cola")
            corta = d < lejos - 0.01
            caben = int(d / largo + 1e-9)
            detalle = (f"A {d:.1f} m del anillo; el Manual recomienda {lejos:.0f} m o más"
                       f"{' en una miniglorieta' if mini else ''}, para que el peatón no cruce donde los "
                       "vehículos entran y salen.")
            h.append(Hallazgo(ADVERTENCIA if corta else CUMPLE, lugar, "Cebra en la glorieta", detalle,
                              norma.cita(clave)))
            if d < (lejos if mini else norma.valor("cola_glorieta")) - 0.01 and acc.lista_salidas():
                h.append(Hallazgo(
                    ADVERTENCIA, lugar, "Bloqueo del anillo por cola",
                    f"Entre el anillo y la cebra, a {d:.1f} m, {'cabe' if caben == 1 else 'caben'} {caben} "
                    f"{'vehículo' if caben == 1 else 'vehículos'} por carril de salida, de {largo:.0f} m cada uno. Si se "
                    "detienen más ante el peatón o el semáforo, la cola llega al anillo y lo bloquea.",
                    norma.cita("cola_glorieta")))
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
                "demarcación. Su capacidad se estima por brechas y no depende del ciclo; no se le descuenta "
                "el efecto de los peatones."
                + (" La ecuación se calibró hasta con dos carriles de entrada y dos en el anillo; aquí se usa "
                   "la de dos." if max(entran, len(geo.anillo.radios)) > 2 else ""),
                f"{norma.cita('ceda_glorieta')}; {norma.cita('capacidad_glorieta')}"))
    return h + _bicicletas_en_glorieta(geo, norma)


def _medidas_glorieta(geo: Geometria, norma: Normativa) -> list[Hallazgo]:
    """Tabla 6.5 del INVIAS (2008) y capacidad de los tramos de entrecruzamiento.

    La tabla es para glorietas convencionales. En una miniglorieta lo que no la cumple es una advertencia.
    """
    h, inter, anillo, v = [], geo.inter, geo.anillo, norma.valor
    mini = inter.glorieta.clase == "mini"

    def revisar(ok, lugar, tema, medida, falla, clave, nota=""):
        """`medida` describe el valor y `falla` el límite que no cumple."""
        if not ok:
            medida += f" {falla}"
        if not ok and mini:
            nota += " Es una miniglorieta: se admite, y debe justificarse en el diseño."
        h.append(Hallazgo(CUMPLE if ok else ADVERTENCIA if mini else INCUMPLE, lugar, tema,
                          f"{medida}.{nota}", norma.cita(clave)))

    def minimo(valor, lugar, tema, medida, clave, nota=""):
        limite, ok = v(clave), valor >= v(clave) - 0.005
        revisar(ok, lugar, tema, medida + (f" ≥ mínimo INVIAS ({limite:g} m)" if ok else ""),
                f"< mínimo INVIAS ({limite:g} m)", clave, nota)

    isla = 2 * inter.glorieta.radio_isla
    minimo(isla, "Glorieta", "Isleta central",
           f"Diámetro de la isleta central ({isla:.1f} m, radio {isla / 2:.1f} m)", "isleta_diametro")
    minimo(2 * anillo.exterior, "Glorieta", "Círculo inscrito",
           f"Diámetro del círculo inscrito ({2 * anillo.exterior:.1f} m)", "inscrito_diametro")
    for a, acc in inter.accesos.items():
        g = geo.accesos[a]
        for lado, nombre, hay in ((0, "entrada", acc.carriles), (1, "salida", acc.lista_salidas())):
            if not hay:
                continue
            radio, pedido = g.curvas[lado][2], anillo.radio_pedido(a, lado)
            nota = (f" Se pidieron {pedido:.1f} m y no caben entre los dos accesos: amplíe la isla central o "
                    "reduzca carriles." if radio < pedido - 0.005 else "")
            minimo(radio, f"Acceso {NOMBRE_ACCESO[a]}", f"Radio de {nombre}",
                   f"Radio de {nombre} ({radio:.1f} m)", f"radio_{nombre}", nota)
    secciones = secciones_del_anillo(geo)
    ancho, limite = sum(c.ancho for c in inter.glorieta.carriles), v("entrecruzamiento_ancho")
    revisar(ancho <= limite + 0.005, "Glorieta", "Ancho de entrecruzamiento",
            f"Ancho del anillo W ({ancho:.1f} m)", f"> máximo INVIAS ({limite:g} m)", "entrecruzamiento_ancho")
    bajo, alto = v("relacion_wl_min"), v("relacion_wl_max")
    for s in secciones:
        lugar = f"Anillo, de {NOMBRE_ACCESO[s.acceso]} a {NOMBRE_ACCESO[s.siguiente]}"
        wl = s.relacion
        revisar(bajo - 0.005 <= wl <= alto + 0.005, lugar, "Relación W/L",
                f"W/L = {s.ancho:.1f}/{s.largo:.1f} = {wl:.2f}",
                f"fuera del rango INVIAS ({bajo:.2f} a {alto:.2f})", "relacion_wl_min")
        if s.demanda:
            ok, uso = s.demanda <= s.capacidad, v("entrecruzamiento_diseno")
            detalle = (f"Demanda ({s.demanda:.0f} veh/h) {'≤' if ok else '>'} capacidad Qp ({s.capacidad:.0f} veh/h), "
                       f"con e = {s.entrada:.1f} m.")
            holgada = s.demanda <= uso * s.capacidad
            if ok and not holgada:
                detalle += f" Pasa del {100 * uso:.0f} % de la capacidad que se recomienda para diseño."
            if not ok and inter.glorieta.modo != "yield":
                detalle += " Los semáforos separan estos flujos; la fórmula es para glorietas sin ellos."
            h.append(Hallazgo(
                CUMPLE if holgada else ADVERTENCIA if ok else INCUMPLE if inter.glorieta.modo == "yield" and not mini else ADVERTENCIA,
                lugar, "Capacidad de entrecruzamiento", detalle, norma.cita(
                    "entrecruzamiento_diseno" if ok and not holgada else "entrecruzamiento_capacidad")))
    return h + (_miniglorieta(geo, norma) if mini else [])


def _miniglorieta(geo: Geometria, norma: Normativa) -> list[Hallazgo]:
    """Medidas de la guía de la UPTC (2021). Son recomendaciones: lo que no las cumple es una advertencia."""
    h, inter, v = [], geo.inter, norma.valor

    def rango(valor, bajo, alto, lugar, tema, medida, clave, nota=""):
        ok = bajo - 0.005 <= valor <= alto + 0.005
        h.append(Hallazgo(CUMPLE if ok else ADVERTENCIA, lugar, tema,
                          f"{medida}; la UPTC recomienda entre {bajo:g} y {alto:g} m.{nota}", norma.cita(clave)))

    inscrito = 2 * geo.anillo.exterior
    nota = (f" Con menos de {v('mini_inscrito_c3'):g} m un camión C3 no hace bien sus giros."
            if inscrito < v("mini_inscrito_c3") else "")
    rango(inscrito, v("mini_inscrito_min"), v("mini_inscrito_max"), "Miniglorieta", "Círculo inscrito de miniglorieta",
          f"Diámetro del círculo inscrito ({inscrito:.1f} m)", "mini_inscrito_min", nota)
    for i, c in enumerate(inter.glorieta.carriles, 1):
        rango(c.ancho, v("mini_carril_min"), v("mini_carril_max"), "Miniglorieta", "Carril del anillo",
              f"Ancho del carril {i} del anillo ({c.ancho:.2f} m)", "mini_carril_min")
    if len(inter.glorieta.carriles) > 1:
        h.append(Hallazgo(ADVERTENCIA, "Miniglorieta", "Carriles del anillo",
                          f"El anillo tiene {len(inter.glorieta.carriles)} carriles; una miniglorieta tiene uno.",
                          norma.cita("mini_acceso_min")))
    if len(inter.accesos) > v("mini_ramales"):
        h.append(Hallazgo(ADVERTENCIA, "Miniglorieta", "Número de ramales",
                          f"Tiene {len(inter.accesos)} ramales; no se justifican más de {v('mini_ramales'):.0f}.",
                          norma.cita("mini_ramales")))
    for a, acc in inter.accesos.items():
        lugar = f"Acceso {NOMBRE_ACCESO[a]}"
        for sentido, carriles in (("entrada", acc.carriles), ("salida", acc.lista_salidas())):
            for c in (c for c in carriles if c.tipo == MIXTO):
                rango(c.ancho, v("mini_acceso_min"), v("mini_acceso_max"), lugar, f"Ancho de {sentido}",
                      f"Ancho del carril de {sentido} ({c.ancho:.2f} m)", "mini_acceso_min")
        if acc.velocidad > v("mini_velocidad"):
            h.append(Hallazgo(ADVERTENCIA, lugar, "Velocidad de llegada",
                              f"{acc.velocidad:.0f} km/h; las miniglorietas son para vías de {v('mini_velocidad'):.0f} "
                              "km/h o menos.", norma.cita("mini_velocidad")))
    return h


def _bicicletas_en_glorieta(geo: Geometria, norma: Normativa) -> list[Hallazgo]:
    """Tratamiento ciclista elegido, si hay bicicletas o carriles bici."""
    inter, h, v = geo.inter, [], norma.valor
    demandas = asignar_demanda(inter)
    con_carril = [a for a, acc in inter.accesos.items() if any(c.tipo == BICI for c in acc.carriles)]
    bicis = sum(d.volumen.bicicletas for d in demandas)
    if not bicis and not con_carril and not inter.glorieta.senda_bici:
        return h
    if inter.glorieta.senda_bici:
        h.append(Hallazgo(
            ADVERTENCIA, "Glorieta", "Senda ciclista segregada",
            "La bicicleta rodea el anillo por fuera y cruza los otros ramales junto a la cebra, donde espera "
            "como el peatón. No suma al flujo circulante. Demarque esos cruces aparte de la cebra y, si hay "
            "más de un carril por sentido, protéjalos.", norma.cita("senda_glorieta")))
        if mezcladas := [a for a, acc in inter.accesos.items() if acc.carriles and a not in con_carril]:
            h.append(Hallazgo(
                ADVERTENCIA, "Glorieta", "Accesos sin carril bici",
                f"Las bicicletas de {', '.join(NOMBRE_ACCESO[a] for a in mezcladas)} entran por los carriles "
                "mixtos y circulan por el anillo. Agregue un carril bici para que usen la senda.",
                norma.cita("senda_glorieta")))
        return h
    dia = sum(d.volumen.total - d.volumen.bicicletas for d in demandas) / v("bici_mezclada_hora")
    motivos = []
    if len(geo.anillo.radios) > 1:
        motivos.append(f"el anillo tiene {len(geo.anillo.radios)} carriles")
    if dia > v("bici_mezclada_volumen"):
        motivos.append(f"entran unos {dia:.0f} veh/día, más de {v('bici_mezclada_volumen'):.0f}, si la hora "
                       "pico es el 10 % del día")
    h.append(Hallazgo(
        ADVERTENCIA if motivos else CUMPLE, "Glorieta", "Bicicletas mezcladas con el tráfico",
        "Circulan por el anillo y cada una cuenta como 0,5 automóviles (INVIAS 2008, tabla 6.9). "
        + (f"No se recomienda: {' y '.join(motivos)}. Prefiera la senda segregada." if motivos else
           "Se admite en glorietas de un carril y poco volumen."), norma.cita("bici_mezclada_volumen")))
    return h


def _cruces_y_canales(geo: Geometria, puntos, norma: Normativa) -> list[Hallazgo]:
    """Cruces por etapas, derechas canalizadas, calzadas laterales, y glorietas con avenida o con solo cebras."""
    h, inter, refugio = [], geo.inter, norma.valor("refugio_ancho")
    grupo = {c: g for g in formar_grupos(geo) for c in g.claves}
    for a, acc in inter.accesos.items():
        g, lugar = geo.accesos[a], f"Acceso {NOMBRE_ACCESO[a]}"
        if g.cebra_ini is not None and (acc.cebra.por_mitades or inter.solo_cebras) and g.carriles and g.salidas:
            protege = any(isla.clase != "separator" and cubre_cebra(geo, a, isla)
                          and any(f - i >= refugio - 1e-6 for i, f in isla_en_cebra(geo, a, isla))
                          for isla in geo.islas if isla.acceso == a)
            etapas = ", ".join(f"{p.codigo} de {sum(largos_de_tramos(geo, a, p.codigo)):.1f} m con verde mínimo de "
                               f"{verde_minimo_peatonal(geo, a, p.codigo)} s" for p in g.partes if p.clase in (ENTRADA, SALIDA))
            h.append(Hallazgo(
                CUMPLE if protege else INCUMPLE, lugar, "Cruce por mitades",
                f"La cebra se cruza en dos etapas: {etapas}." if protege else
                "La cebra se cruza en dos etapas y el peatón no tiene dónde esperar en el medio. Ponga un separador que "
                f"sirva de refugio, de {refugio:.2f} m o más, que cubra la cebra de borde a borde.",
                norma.cita("refugio_ancho")))
        if acc.canal_derecha and not geo.anillo:
            isla = next((x for x in geo.islas if x.seleccion == ["canal", a]), None)
            if not g.canal or isla is None:
                h.append(Hallazgo(
                    INCUMPLE, lugar, "Derecha canalizada",
                    "No se puede dibujar: el último carril de entrada debe ser solo de derecha y debe haber otro a su lado."
                    if not g.canal else "No cabe la isla entre el canal y los demás carriles. Amplíe el radio del canal.",
                    norma.cita("isla_trayectoria")))
            elif acc.canal_derecha.cede:
                h.append(Hallazgo(
                    ADVERTENCIA, lugar, "Derecha canalizada",
                    "Gira sin semáforo: cede el paso al peatón y a la vía a la que entra, con la señal SR-02. Su "
                    "capacidad se estima por brechas, como si los vehículos de esa vía llegaran al azar.",
                    norma.cita("isla_trayectoria")))
        cortan = dict.fromkeys(
            f"{p.a} ({p.tray_a.clave}) y {p.b} ({p.tray_b.clave})" for p in puntos
            if p.tray_b and p.tipo in ("cruce", "convergencia") and p.tray_a.acceso == p.tray_b.acceso == a
            and g.calzada(p.tray_a.carril) != g.calzada(p.tray_b.carril)
            and grupo[p.tray_a.clave] is grupo[p.tray_b.clave])
        if cortan and not geo.anillo:
            h.append(Hallazgo(
                INCUMPLE, lugar, "Giro que corta la calzada lateral",
                f"Reciben el mismo verde y sus recorridos se cruzan: {'; '.join(cortan)}. Pase el giro a la calzada "
                "contigua o no repita el mismo movimiento en las dos, para que tengan grupos distintos.",
                norma.cita("isla_trayectoria")))
    if inter.solo_cebras:
        h.append(Hallazgo(
            ADVERTENCIA, "Glorieta", "Semáforos solo en las cebras",
            "Los semáforos detienen las entradas y las salidas ante cada cebra. En el anillo, las entradas ceden el paso "
            "y esa demora no está en el resultado. Las cebras se coordinan en dos tiempos.", norma.cita("cola_glorieta")))
    if geo.avenida:
        a, b = geo.avenida
        cruzan = dict.fromkeys(t.codigo for t in geo.trayectorias if t.arco and t.acceso in geo.avenida
                               and t.clase in (IZQUIERDA, GIRO_U))
        h.append(Hallazgo(
            ADVERTENCIA, "Glorieta", "Avenida que atraviesa la glorieta",
            f"Los directos entre {a} y {b} pasan por el centro y cortan el anillo dos veces. Se calcula una sola línea de "
            "detención por acceso; no hay línea de espera dentro de la isla."
            + (f" Los movimientos {', '.join(cruzan)} vuelven a cortar la avenida desde el anillo con su propio verde: "
               "necesitan esa línea interior, o prohibirse." if cruzan else ""), norma.cita("anillo")))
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
        if any(c.tipo == BICI for c in acc.carriles) and not inter.sin_semaforo(a):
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
        if isla.seleccion[:1] == ["canal"]:  # su propio carril se desvía por el canal antes de la isla
            a = isla.seleccion[1]
            invadidos.pop((a, "entrada", len(geo.accesos[a].carriles) - 1), None)
        for (a, sentido, i), ancho in invadidos.items():
            pisados.add((a, sentido, i))
            h.append(Hallazgo(
                INCUMPLE, lugar, "Isla sobre un carril",
                f"Invade {ancho:.2f} m del carril de {sentido} {a}{i + 1}. Muévala, angóstela o "
                "amplíe el espacio entre calzadas.", norma.cita("isla_trayectoria"),
            ))
        pisan = dict.fromkeys(
            t.codigo for t in geo.trayectorias
            if not (t.senda and isla.acceso)  # la senda cruza cada ramal, y el separador se corta allí
            and (t.acceso, "entrada", t.carril) not in pisados
            and (t.salida, "salida", t.carril_salida) not in pisados and _pisa(t, isla.vertices, _ancho_junto_a(geo, t, isla)))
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
        if isla.seleccion[:1] == ["canal"]:
            completa = True
            detalle = (f"Ocupa {f - i:.2f} m de {donde}; mínimo {minimo:.2f} m. El peatón espera en ella antes de "
                       "cruzar el canal." + ("" if ancho else " Aumente el radio del canal."))
        elif ancho and completa and geo.por_mitades(a):
            detalle += " El peatón espera en él entre las dos etapas."
        elif ancho and completa:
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


def _ancho_junto_a(geo: Geometria, t, isla) -> float:
    """Junto a la isla central el vehículo ya va por un carril del anillo, no por el ancho del de entrada."""
    if geo.anillo and t.arco and isla.nombre.startswith("Isla central"):
        return min(t.ancho, geo.inter.glorieta.carriles[t.arco.carril].ancho)
    return t.ancho


def _pisa(t, vertices, ancho) -> bool:
    """La franja de medio carril a cada lado de la línea media toca el polígono."""
    s = np.arange(0, t.s[-1], 0.25)
    p, v = t.en(s), np.array(vertices, dtype=float)
    q, w = v, np.roll(v, -1, axis=0) - v
    d = p[:, None] - q[None]
    largo = np.maximum((w**2).sum(1), 1e-12)
    k = np.clip((d * w).sum(-1) / largo, 0, 1)
    if np.linalg.norm(d - k[..., None] * w, axis=-1).min() < ancho / 2 - 0.05:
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
            if datos.glorieta and BICI in (a.tipo, b.tipo) and datos.senda:
                continue  # cruza los otros ramales con la cebra; ya está en el diagnóstico de la glorieta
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


def _tiempos(plan, datos, norma: Normativa, fallas) -> list[Hallazgo]:
    """Ciclo, amarillos y seguridad de un plan semafórico."""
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
    return h


def diagnosticar_plan(
    plan, datos, resultados, norma: Normativa, fallas, largos=None
) -> list[Hallazgo]:
    """`largos` es la longitud de cada carril de entrada, si se conoce, para compararla con la cola."""
    h = []
    if plan.fases:
        h += _tiempos(plan, datos, norma, fallas)
    else:
        h.append(Hallazgo(
            CUMPLE, "Glorieta", "Control sin semáforos",
            "Todas las entradas ceden el paso: no hay ciclo, fases ni entretiempos. La capacidad, la demora y el "
            "nivel salen de la aceptación de brechas.", norma.cita("capacidad_glorieta")))
    for r in resultados:
        if r.carril.flujo and r.saturacion > datos.par.saturacion_objetivo:
            h.append(Hallazgo(
                INCUMPLE if r.saturacion > 1 else ADVERTENCIA,
                f"Carril {r.carril.acceso}{r.carril.indice + 1}", "Capacidad",
                f"Grado de saturación {r.saturacion:.2f}; "
                f"objetivo {datos.par.saturacion_objetivo:.2f}.",
                norma.cita("capacidad_glorieta" if r.carril.cede else "saturacion"),
            ))
        largo = largos and largos[r.carril.acceso, r.carril.indice]
        if largo and r.cola > largo:
            h.append(Hallazgo(
                ADVERTENCIA, f"Carril {r.carril.acceso}{r.carril.indice + 1}", "Longitud de cola",
                f"La cola llega a {r.cola:.0f} m y el carril mide {largo:.0f} m.",
            ))
    h += [Hallazgo(ADVERTENCIA, "Plan", "Programación", p) for p in plan.problemas]
    return h
