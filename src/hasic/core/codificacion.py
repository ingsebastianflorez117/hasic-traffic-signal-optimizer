"""Codificación de movimientos usada en Colombia junto con RILSA.

Los accesos se nombran por el lado desde el que llega el tránsito.

    Directos      1 N->S    2 S->N    3 O->E    4 E->O
    Izquierdas    5 N->E    6 S->O    7 O->N    8 E->S
    Derechas   9(1) N->O 9(2) S->E 9(3) O->S 9(4) E->N
    Giros en U 10(1) N->N 10(2) S->S 10(3) O->O 10(4) E->E
    Peatones     21 cruza el acceso N, 22 el S, 23 el O, 24 el E

En el editor geométrico, el mismo movimiento puede tener carriles de varios tipos. Los de BRT y
bicicleta llevan un sufijo, porque son corrientes distintas: "1", "1 BRT" y "1 bici".
"""

from __future__ import annotations

ACCESOS = ("N", "S", "O", "E")
NOMBRE_ACCESO = {"N": "Norte", "S": "Sur", "O": "Oeste", "E": "Este"}
RUMBO_ESTANDAR = {"N": 0.0, "E": 90.0, "S": 180.0, "O": 270.0}

IZQUIERDA, DIRECTO, DERECHA, GIRO_U = "izquierda", "directo", "derecha", "giro_u"
GIROS = (IZQUIERDA, DIRECTO, DERECHA, GIRO_U)
NOMBRE_GIRO = {
    IZQUIERDA: "Izquierda",
    DIRECTO: "Directo",
    DERECHA: "Derecha",
    GIRO_U: "Giro en U",
}

_DESTINO = {
    "N": {DIRECTO: "S", IZQUIERDA: "E", DERECHA: "O", GIRO_U: "N"},
    "S": {DIRECTO: "N", IZQUIERDA: "O", DERECHA: "E", GIRO_U: "S"},
    "O": {DIRECTO: "E", IZQUIERDA: "N", DERECHA: "S", GIRO_U: "O"},
    "E": {DIRECTO: "O", IZQUIERDA: "S", DERECHA: "N", GIRO_U: "E"},
}


MIXTO, BRT, BICI = "mixed", "brt", "bici"  # tipos de carril, como en el JSON
TIPOS_CARRIL = (MIXTO, BRT, BICI)
USUARIO = {MIXTO: "vehicle", BRT: "brt", BICI: "bici"}
PEATON = "ped"
NOMBRE_TIPO = {MIXTO: "Mixto", BRT: "BRT", BICI: "Bicicleta"}
_SUFIJO = {MIXTO: "", BRT: " BRT", BICI: " bici"}


def destino(acceso: str, giro: str) -> str:
    """Acceso por el que sale un vehículo que entra por `acceso` y hace `giro`."""
    return _DESTINO[acceso][giro]


def codigo(acceso: str, giro: str) -> str:
    """Código del movimiento, por ejemplo ``codigo("N", "derecha") == "9(1)"``."""
    n = ACCESOS.index(acceso) + 1
    return {DIRECTO: f"{n}", IZQUIERDA: f"{n + 4}", DERECHA: f"9({n})", GIRO_U: f"10({n})"}[giro]


def codigo_flujo(acceso: str, giro: str, tipo: str = MIXTO) -> str:
    """Código de la corriente de un tipo de carril, por ejemplo ``"1 BRT"``."""
    return codigo(acceso, giro) + _SUFIJO[tipo]


def codigo_peatonal(acceso: str) -> str:
    return f"2{ACCESOS.index(acceso) + 1}"


CODIGOS_VEHICULARES = {codigo(a, g): (a, g) for a in ACCESOS for g in GIROS}
CODIGOS_PEATONALES = {codigo_peatonal(a): a for a in ACCESOS}


def clave_orden(cod: str) -> tuple[int, int]:
    """Ordena 1, 2, ..., 8, 9(1), ..., 10(4), 21, ..."""
    cod = cod.partition(" ")[0]
    base, _, resto = cod.partition("(")
    return int(base), int(resto.rstrip(")") or 0)


def nombre_grupo(codigos) -> str:
    """Nombre de un grupo semafórico, p. ej. ``1-9(1)`` para directo y derecha del Norte."""
    partes = [c.partition(" ") for c in sorted(codigos, key=clave_orden)]
    return "-".join(p[0] for p in partes) + "".join(partes[0][1:])
