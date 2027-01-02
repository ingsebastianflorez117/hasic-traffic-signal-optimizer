"""Colores y formas de la planta que comparten las figuras, la ventana y la versión web."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..core.codificacion import BICI, BRT, CICLO, MIXTO, NOMBRE_TIPO, SALIDA, clase_giro
from ..core.entretiempos import largos_de_tramos, longitud_cruce
from ..core.geometria import Geometria
from ..core.glorieta import ensanche

TINTA, TINTA_SUAVE, GUIA = "#1f2328", "#59636e", "#d9dde2"
CALZADA, ANDEN, SEPARADOR = "#6b7178", "#eef0ea", "#b9c6a7"
VERDE, AMARILLO, ROJO, DESPEJE = "#2e9e5b", "#f2b705", "#cf4040", "#e9a3a3"
VERDE_CLARO = "#a9d9bc"
REMATE = 4.0  # m de la punta en que termina un carril exclusivo antes del cruce
PREVIO_MINIMO = 6.0  # m entre la cebra y el cruce para prolongar ahí los carriles
INTERMITENTE = 2  # s al final del verde peatonal; máximo del Manual 2024, 4.6.5
COLOR_CARRIL = {BRT: "#c62828", BICI: "#1565c0"}  # los mixtos conservan el color de la calzada
COLOR_ISLA = {"island": "#b9c6a7", "separator": "#9a9489", "refuge": "#f0d48a"}
NOMBRE_ISLA = {"island": "Isla", "separator": "Separador", "refuge": "Refugio peatonal"}
COLOR_PUNTO = {
    "cruce": "#cf4040",
    "convergencia": "#eb8a1c",
    "divergencia": "#0f8b8d",
    "proximidad": "#8b5fc7",
    "peatonal": "#2a78d6",
}


def esquinas_rectangulo(g, t0, t1, d0, d1) -> np.ndarray:
    return np.array([g.punto(t0, d0), g.punto(t0, d1), g.punto(t1, d1), g.punto(t1, d0)])


def tramo_previo(geo: Geometria, g) -> tuple[float, float] | None:
    """Calzada recta entre el cruce y la cebra, si es larga: en las glorietas suele medir 20 m."""
    if not geo.inter.complejo or g.cebra_ini is None or g.cebra_ini - g.tangente < PREVIO_MINIMO:
        return None
    return g.tangente, g.cebra_ini


def carriles_exclusivos(geo: Geometria, g) -> list[tuple[np.ndarray, str]]:
    """Superficie y color de los carriles BRT y bici de un acceso, de entrada y de salida.

    Si hay calzada recta entre la cebra y el cruce, el carril sigue por ella y termina en punta.
    """
    lista, previo = [], tramo_previo(geo, g)
    junto = g.banda_fin if geo.inter.complejo and g.cebra_fin is not None else g.detencion
    for carriles, tipos, ini in ((g.carriles, g.tipos, g.detencion), (g.salidas, g.tipos_salida, junto)):
        for (d, ancho), tipo in zip(carriles, tipos):
            if tipo not in COLOR_CARRIL:
                continue
            m = ancho / 2
            lista.append((esquinas_rectangulo(g, ini, g.lejos, d - m, d + m), COLOR_CARRIL[tipo]))
            if previo:
                t0, t1 = previo
                lista.append((np.array([g.punto(t1, d - m), g.punto(t1, d + m), g.punto(t0 + REMATE, d + m),
                                        g.punto(t0, d), g.punto(t0 + REMATE, d - m)]), COLOR_CARRIL[tipo]))
    return lista


def lineas_de_carril(geo: Geometria, g) -> list[tuple[np.ndarray, bool]]:
    """Líneas entre carriles del mismo sentido, y si son discontinuas.

    Junto a un carril exclusivo la línea es continua (Manual 3.11.2).
    """
    lineas, previo = [], tramo_previo(geo, g)
    for lista, tipos in ((g.carriles, g.tipos), (g.salidas, g.tipos_salida)):
        for (d1, w1), (d2, w2), t1, t2 in zip(lista, lista[1:], tipos, tipos[1:]):
            b = d1 + math.copysign(w1 / 2, d2 - d1)
            if abs(d2 - b) > w2 / 2 + 0.01:
                continue  # entre los dos hay un separador lateral
            lineas.append((np.array([g.punto(g.detencion, b), g.punto(g.lejos, b)]), t1 == t2))
            if previo:
                ini = previo[0] + (0 if t1 == t2 else REMATE)
                lineas.append((np.array([g.punto(ini, b), g.punto(previo[1], b)]), t1 == t2))
    return lineas


def lineas_del_anillo(geo: Geometria) -> list[np.ndarray]:
    """Líneas que separan los carriles del anillo y los de la avenida que lo atraviesa."""
    if not geo.anillo:
        return []
    x = np.linspace(0, 2 * math.pi, 121)
    circulo = np.stack([np.cos(x), np.sin(x)], -1)
    bordes = [r + c.ancho / 2 for r, c in zip(geo.anillo.radios, geo.inter.glorieta.carriles)]
    lineas = [b * circulo for b in bordes[:-1]]
    for a in geo.avenida:  # los carriles de la avenida siguen pintados sobre la isla que atraviesa
        g, t = geo.accesos[a], geo.inter.glorieta.radio_isla
        bordes = [d - w / 2 for d, w in g.carriles[1:]]
        lineas += [np.array([g.punto(t, d), g.punto(-t, d)]) for d in bordes]
    return lineas


def extremos_cebra(g, cebra) -> tuple[float, float]:
    """Extremos dibujados: los medidos o los de la longitud ingresada, centrada en la calzada."""
    ini, fin = g.lado_cebra
    if not cebra.longitud:
        return ini, fin
    centro = (ini + fin) / 2
    return centro - cebra.longitud / 2, centro + cebra.longitud / 2


def rotulo_cebra(geo: Geometria, a: str) -> str:
    """Ancho por longitud, o por cada tramo si un refugio divide el cruce: 4.0 × (8.3 + 8.4) m."""
    ancho = geo.inter.accesos[a].cebra.ancho
    tramos = largos_de_tramos(geo, a)
    if not geo.inter.complejo or len(tramos) == 1:
        return f"{ancho:.1f} × {longitud_cruce(geo, a):.1f} m"
    return f"{ancho:.1f} × ({' + '.join(f'{x:.1f}' for x in tramos)}) m"


def franjas_ciclo(g) -> list[np.ndarray]:
    """Superficie del cruce de la cicloruta que va junto a la cebra."""
    return [] if g.ciclo_ini is None else [esquinas_rectangulo(g, g.ciclo_ini, g.ciclo_fin, *g.lado_cebra)]


def linea_de_cruce(geo: Geometria, grupo) -> tuple[np.ndarray, np.ndarray, np.ndarray, bool]:
    """Extremos de la parte del cruce que controla un grupo, lugar de su rótulo y si es de bicicletas."""
    g = geo.accesos[grupo.acceso]
    parte = g.parte(grupo.codigos[0])
    ciclo = parte.clase == CICLO
    t = (g.ciclo_ini + g.ciclo_fin) / 2 if ciclo else (g.cebra_ini + g.cebra_fin) / 2
    ini, fin = (g.lado_cebra[0] + x for x in (parte.ini, parte.fin))
    if parte.clase == SALIDA:
        rotulo = g.punto(t, ini - 3)
    elif ciclo:
        rotulo = g.punto(t + (3 if g.ciclo_ini > g.cebra_ini else -2), fin + 5)
    else:
        rotulo = g.punto(t, fin + 3 if fin > g.lado_cebra[1] - 0.1 else (ini + fin) / 2)
    return g.punto(t, ini), g.punto(t, fin), rotulo, ciclo


def franjas_cebra(g, extremos=None) -> list[np.ndarray]:
    """Franjas de 0,40 m separadas 0,40 m a lo ancho del cruce."""
    ini, fin = extremos or g.lado_cebra
    n = max(1, int((fin - ini) / 0.8))
    margen = (fin - ini - (n * 0.8 - 0.4)) / 2
    return [
        esquinas_rectangulo(
            g, g.cebra_ini, g.cebra_fin, ini + margen + k * 0.8, ini + margen + k * 0.8 + 0.4
        )
        for k in range(n)
    ]


def flechas_carril(g, desvio: float, giros, t: float) -> list[np.ndarray]:
    """Líneas de las flechas de un carril, como polilíneas que terminan en la punta."""
    lineas = []
    base = g.punto(t + 4.0, desvio)
    for giro in dict.fromkeys(clase_giro(g.nombre, x) for x in giros):
        if giro == "directo":
            lineas.append(np.array([base, g.punto(t, desvio)]))
        elif giro == "giro_u":
            lineas.append(
                np.array([base, g.punto(t + 1.2, desvio), g.punto(t + 1.2, desvio - 0.9),
                          g.punto(t + 2.6, desvio - 0.9)])
            )
        else:
            lado = 1.0 if giro == "derecha" else -1.0
            lineas.append(
                np.array([base, g.punto(t + 1.5, desvio), g.punto(t + 1.5, desvio + lado)])
            )
    return lineas


def puntos_isla(isla) -> np.ndarray:
    if isla.vertices:
        return np.array(isla.vertices, dtype=float)
    a, b = isla.largo / 2, isla.ancho / 2
    if isla.forma == "triangular":
        p = np.array([[-a, -b], [a, -b], [-a, b]])
    else:
        p = np.array([[-a, -b], [a, -b], [a, b], [-a, b]])
    r = math.radians(isla.rotacion)
    return p @ np.array([[math.cos(r), math.sin(r)], [-math.sin(r), math.cos(r)]]) + [
        isla.x, isla.y
    ]


@dataclass
class Cabeza:
    """Cabeza semafórica vehicular de un acceso."""

    punto: np.ndarray
    lateral: float  # m al eje del acceso, positivo hacia la entrada
    tipo: str  # del carril que controla
    lugar: str


def cabezas(geo: Geometria, a: str) -> list[Cabeza]:
    """Cabezas de un acceso del editor geométrico, a la altura de la línea de detención.

    Las `faces` del acceso son de los carriles mixtos: la primera en el andén derecho, la segunda al otro lado
    de la calzada y las demás en ménsula. Con señal por carril va una sobre cada carril. Cada
    carril BRT o bici tiene además la suya.
    """
    g, acc = geo.accesos[a], geo.inter.accesos[a]
    n = acc.caras_semaforo
    if not g.carriles or n < 1 or geo.inter.sin_semaforo(a):
        return []
    mixtos = [(i, d) for i, (d, _) in enumerate(g.carriles) if g.tipos[i] == MIXTO]
    lista: list[tuple[float, str, str]] = []
    if mixtos:
        fuera = ensanche(g.detencion, *g.curvas[0]) if g.canal else 0.0
        anden = (g.borde_entrada + fuera + 1.2, MIXTO, "Poste en el andén derecho")
        por_carril = geo.inter.glorieta is not None and geo.inter.glorieta.modo == "per_lane"
        if por_carril:
            lista = [(d, MIXTO, f"Ménsula, sobre el carril {a}{i + 1}") for i, d in mixtos][:n]
            lista += [anden] if n > len(lista) else []
        else:
            borde = g.carriles[0][0] - g.carriles[0][1] / 2
            otro = ((borde - acc.separador / 2, MIXTO, "Poste en el separador") if acc.separador >= 0.6
                    else (mixtos[0][1], MIXTO, "Ménsula, sobre el carril interior"))
            lista = [anden, otro][:n]
        faltan = n - len(lista)
        ini, fin = mixtos[0][1], mixtos[-1][1]
        lista += [(ini + (fin - ini) * (k + 1) / (faltan + 1), MIXTO, "Ménsula, sobre la calzada")
                  for k in range(faltan)]
    lista += [(d, t, f"Propia del carril {NOMBRE_TIPO[t]} {a}{i + 1}")
              for i, ((d, _), t) in enumerate(zip(g.carriles, g.tipos)) if t != MIXTO]
    t = g.detencion + acc.ancho_linea_detencion / 2 - acc.avance_semaforo
    salida = []
    for (d, tipo, lugar), propio in zip(lista, [*acc.laterales_semaforo, *[None] * len(lista)]):
        if propio is not None:
            d, lugar = propio, f"{lugar} (movida)"
        salida.append(Cabeza(g.punto(t, d), d, tipo, lugar))
    return salida


def linea_de_detencion(g, acc) -> np.ndarray:
    ini = g.carriles[0][0] - g.carriles[0][1] / 2
    fuera = ensanche(g.detencion, *g.curvas[0]) if g.canal else 0.0
    return esquinas_rectangulo(g, g.detencion, g.detencion + acc.ancho_linea_detencion, ini, g.borde_entrada + fuera)


def posiciones_semaforos(geo: Geometria, a: str) -> list[np.ndarray]:
    """Ubicación esquemática de las caras: junto a la línea de detención y sobre ménsula."""
    if geo.inter.complejo:
        return [c.punto for c in cabezas(geo, a)]
    g, n = geo.accesos[a], geo.inter.accesos[a].caras_semaforo
    if not g.carriles or n < 1:
        return []
    dentro = g.carriles[0][0] - g.carriles[0][1] / 2
    fuera = g.borde_entrada + 1.2
    return [
        g.punto(g.detencion + 0.4, fuera + (dentro - fuera) * (k / max(1, n - 1)) * 0.7)
        for k in range(n)
    ]


def tramos_separador(g, acc) -> list[tuple[float, float]]:
    lejos = g.lejos
    if g.cebra_ini is None:
        return [(g.detencion, lejos)]
    if acc.cebra.refugio:  # nariz de protección antes de la cebra
        return [(max(0.0, g.cebra_ini - 1.0), g.cebra_ini), (g.cebra_fin, lejos)]
    return [(g.cebra_fin, lejos)]
