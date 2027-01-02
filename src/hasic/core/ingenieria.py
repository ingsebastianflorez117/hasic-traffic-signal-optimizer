"""Fórmulas de «Ingeniería de Tránsito. Fundamentos y aplicaciones», 9.ª edición.

Cal y Mayor R. y Cárdenas G., Alfaomega, 2018. Aquí van solo las que HASIC no tenía; cada función dice su
ecuación y página. Son un complemento: la norma del proyecto es el Manual de Señalización Vial 2024, con RILSA.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

FUENTE = "Cal y Mayor y Cárdenas, Ingeniería de Tránsito, 9.ª edición (2018)"
# Automóviles directos equivalentes de la vuelta a la izquierda (tabla 13.4, pág. 513): flujo opuesto en
# veh/h y valor para 1, 2 y 3 carriles opuestos.
FLUJO_OPUESTO = (0, 200, 400, 600, 800, 1000, 1200)
IZQUIERDA_PERMITIDA = {
    1: (1.1, 2.5, 5.0, 10.0, 13.0, 15.0, 15.0),
    2: (1.1, 2.0, 3.0, 5.0, 8.0, 13.0, 15.0),
    3: (1.1, 1.8, 2.5, 4.0, 6.0, 10.0, 15.0),
}
IZQUIERDA_PROTEGIDA = 1.05
# De la vuelta a la derecha, según los peatones por hora del cruce (tabla 13.5, pág. 513).
PEATONES = (0, 50, 200, 400, 800)
DERECHA_CON_PEATONES = (1.18, 1.21, 1.32, 1.52, 2.14)
# Ancho de carril (HCM 2010, cuadro 18-13, al que remite la pág. 464): menos de 10 pies y más de 12,9.
ANCHO_ANGOSTO, ANCHO_AMPLIO = 3.05, 3.93
# Tipo de llegada: relación de pelotón Rp (pág. 468) y factor suplementario fPA (pág. 471).
LLEGADAS = {1: (0.33, 1.0), 2: (0.67, 0.93), 3: (1.0, 1.0), 4: (1.33, 1.15), 5: (1.67, 1.0), 6: (2.0, 1.0)}
ALEATORIA = 3
REACCION, DESACELERACION, LARGO_VEHICULO = 1.0, 3.05, 6.10  # s, m/s² y m (ejemplos 13.1 y 13.2)
RANGO_CICLO = (0.75, 1.5)  # del ciclo óptimo (pág. 512)


def interpolar(x: float, xs, ys) -> float:
    """Interpolación lineal; fuera de la tabla rige el valor del extremo."""
    if x <= xs[0]:
        return ys[0]
    for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ys[-1]


# --- flujo de saturación ------------------------------------------------------------------------
def equivalente_izquierda(opuesto: float, carriles: int) -> float:
    """EVI de una izquierda permitida (tabla 13.4)."""
    return interpolar(opuesto, FLUJO_OPUESTO, IZQUIERDA_PERMITIDA[min(3, max(1, carriles))])


def equivalente_derecha(peatones: float) -> float:
    """EVD de una derecha que cede a los peatones (tabla 13.5)."""
    return interpolar(peatones, PEATONES, DERECHA_CON_PEATONES)


def factor_ancho(ancho: float) -> float:
    return 0.96 if ancho < ANCHO_ANGOSTO else 1.04 if ancho > ANCHO_AMPLIO else 1.0


def factor_pendiente(pendiente: float) -> float:
    """fg = 1 - Pg/200 (12.36), para pendientes de -6 a +10 %."""
    return 1 - min(10.0, max(-6.0, pendiente)) / 200


def factor_estacionamiento(maniobras: float, carriles: int = 1) -> float:
    """fp (12.37), con un carril de estacionamiento junto al grupo y hasta 180 maniobras por hora."""
    return max(0.05, (carriles - 0.1 - 18 * min(maniobras, 180) / 3600) / carriles)


def factor_buses(paradas: float, carriles: int = 1) -> float:
    """fbb (12.38), con hasta 250 buses por hora que paran a menos de 76 m."""
    return max(0.05, (carriles - 14.4 * min(paradas, 250) / 3600) / carriles)


def factor_giros(giros) -> float:
    """1 / (1 + Σ p·(E - 1)), con pares (proporción del flujo del carril, equivalente E).

    Dividir la saturación por esa suma da el mismo q/s que multiplicar cada flujo por su equivalente (13.4).
    """
    return 1 / (1 + sum(p * (e - 1) for p, e in giros))


# --- intervalo de cambio y ciclo ----------------------------------------------------------------
def intervalo_de_cambio(velocidad: float, distancia: float, longitud: float = LARGO_VEHICULO,
                        reaccion: float = REACCION, desaceleracion: float = DESACELERACION) -> tuple[float, float]:
    """(amarillo, todo rojo) = (t + v/2a, (w + W + L)/v), ecuación 13.1, pág. 510. Velocidad en km/h."""
    v = velocidad / 3.6
    return reaccion + v / (2 * desaceleracion), (distancia + longitud) / v


def saturacion_de_la_interseccion(carga: float, ciclo: float, perdido: float) -> float:
    """Xc = C/(C - L) · Σ(v/s) de los grupos críticos (12.46, pág. 470)."""
    return carga * ciclo / (ciclo - perdido) if ciclo > perdido else math.inf


# --- demora -------------------------------------------------------------------------------------
def factor_coordinacion(llegada: int, lam: float) -> float:
    """PF = (1 - P)·fPA / (1 - g/C), con P = Rp·g/C (12.42 y 12.48)."""
    if llegada == ALEATORIA or lam >= 1:
        return 1.0
    rp, fpa = LLEGADAS[llegada]
    return (1 - min(1.0, rp * lam)) * fpa / (1 - lam)


def factor_aguas_arriba(x: float) -> float:
    """I = 1 - 0,91·Xu^2,68, no menor que 0,09 (12.51). Con Xu = 0 la intersección está aislada."""
    return max(0.09, 1 - 0.91 * min(x, 1.0) ** 2.68)


def demora_por_cola_inicial(cola: float, capacidad: float, x: float, periodo: float) -> float:
    """d3 = 1800·Qb·(1 + u)·t / (c·T), ecuaciones 12.52 a 12.54, pág. 472."""
    if cola <= 0:
        return 0.0
    libre = capacidad * (1 - min(1.0, x))  # lo que sobra por hora para evacuar la cola
    t = min(periodo, cola / libre) if libre > 0 else periodo
    u = 0.0 if t < periodo else 1 - periodo * libre / cola
    return 1800 * cola * (1 + u) * t / (capacidad * periodo)


# --- fenómeno de espera -------------------------------------------------------------------------
@dataclass
class Espera:
    """Cola de un ciclo con llegadas y salidas uniformes, D/D/1 (numeral 11.4.1, págs. 367 a 373)."""

    disipacion: float  # t0, s desde el inicio del verde efectivo
    con_cola: float  # Pq, proporción del ciclo
    detenidos: float  # Ps, proporción de los vehículos
    maxima: float  # Qm, vehículos
    media: float  # Q, vehículos en todo el ciclo
    demora_maxima: float  # dm, s
    demora_total: float  # D, vehículos·s por ciclo
    demora: float  # d, s por vehículo


def espera_dd1(flujo: float, saturacion: float, verde: float, ciclo: float) -> Espera | None:
    """Ecuaciones 11.4 a 11.15. None si la cola no alcanza a disiparse en el verde."""
    llegadas, rojo, rho = flujo / 3600, ciclo - verde, flujo / saturacion
    if rho >= 1:
        return None
    t0 = rho * rojo / (1 - rho)
    if t0 > verde + 1e-9:
        return None
    total = llegadas * rojo**2 / (2 * (1 - rho))
    return Espera(t0, (rojo + t0) / ciclo, (rojo + t0) / ciclo, llegadas * rojo,
                  (rojo + t0) / ciclo * llegadas * rojo / 2, rojo, total,
                  rojo**2 / (2 * ciclo * (1 - rho)))
