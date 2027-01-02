"""Codificación de movimientos usada en Colombia junto con RILSA.

Los accesos se nombran por el lado desde el que llega el tránsito.

    Directos      1 N->S    2 S->N    3 O->E    4 E->O
    Izquierdas    5 N->E    6 S->O    7 O->N    8 E->S
    Derechas   9(1) N->O 9(2) S->E 9(3) O->S 9(4) E->N
    Giros en U 10(1) N->N 10(2) S->S 10(3) O->O 10(4) E->E
    Peatones     21 cruza la entrada N, 22 la S, 23 la O, 24 la E
                 31 cruza la salida S, 32 la N, 33 la E, 34 la O
                 291 a 294 cruzan el canal de la derecha 9(1) a 9(4)
    Bicicletas   un 4 delante del código del vehículo: 41 N->S, 42 S->N, 43 O->E, 44 E->O

Son los códigos de la figura 4-7 del Manual de Planeación y Diseño de Bogotá (2005), los que usa la
Secretaría de Movilidad. La salida del acceso S es 31 porque por ella sale el directo 1. Una cebra que se cruza en
un solo tiempo lleva el código de la entrada.

En el editor geométrico, el mismo movimiento puede tener carriles de varios tipos. El de BRT lleva un
sufijo, porque es otra corriente: "1" y "1 BRT".

Esos códigos solo alcanzan para cuatro accesos. El editor geométrico admite hasta cuatro más, en las
diagonales. Los movimientos que entran o salen por uno de ellos se nombran por su origen y su destino,
como "N>NE", y sus cruces peatonales son 25 (NE), 26 (SE), 27 (SO) y 28 (NO), con 35 a 38 en las
salidas opuestas. Es una convención de HASIC. Los movimientos entre N, S, O y E conservan siempre su código.
"""

from __future__ import annotations

ACCESOS = ("N", "S", "O", "E")
DIAGONALES = ("NE", "SE", "SO", "NO")
TODOS_LOS_ACCESOS = ACCESOS + DIAGONALES
SENTIDO_HORARIO = ("N", "NE", "E", "SE", "S", "SO", "O", "NO")
NOMBRE_ACCESO = {"N": "Norte", "S": "Sur", "O": "Oeste", "E": "Este", "NE": "Nororiente",
                 "SE": "Suroriente", "SO": "Suroccidente", "NO": "Noroccidente"}
RUMBO_ESTANDAR = {a: 45.0 * i for i, a in enumerate(SENTIDO_HORARIO)}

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


_HACIA = "hacia:"  # giros que entran o salen por una diagonal: "hacia:NE"


def giros_de(acceso: str) -> list[str]:
    """Todos los giros posibles desde un acceso, de la izquierda a la derecha y al final la U."""
    if acceso in ACCESOS:
        giros = [*GIROS, *(_HACIA + b for b in DIAGONALES)]
    else:
        giros = [_HACIA + b for b in TODOS_LOS_ACCESOS]
    return sorted(giros, key=lambda g: orden_giro(acceso, g))


def destino(acceso: str, giro: str) -> str:
    """Acceso por el que sale un vehículo que entra por `acceso` y hace `giro`."""
    return giro[len(_HACIA):] if giro.startswith(_HACIA) else _DESTINO[acceso][giro]


def orden_giro(acceso: str, giro: str) -> int:
    """Posición del destino en sentido horario desde el acceso: menor es más a la izquierda."""
    i, j = (SENTIDO_HORARIO.index(x) for x in (acceso, destino(acceso, giro)))
    return (j - i) % 8 or 8


def clase_giro(acceso: str, giro: str) -> str:
    """Izquierda, directo, derecha o giro en U, según la posición de los dos accesos."""
    if giro in GIROS:
        return giro
    n = orden_giro(acceso, giro)
    return GIRO_U if n == 8 else DIRECTO if n == 4 else IZQUIERDA if n < 4 else DERECHA


def son_opuestos(a: str, b: str) -> bool:
    return (SENTIDO_HORARIO.index(a) - SENTIDO_HORARIO.index(b)) % 8 == 4


def nombre_giro(acceso: str, giro: str) -> str:
    nombre = NOMBRE_GIRO[clase_giro(acceso, giro)]
    return nombre if giro in GIROS else f"{nombre} hacia {destino(acceso, giro)}"


def codigo(acceso: str, giro: str) -> str:
    """Código del movimiento, por ejemplo ``codigo("N", "derecha") == "9(1)"``."""
    if giro.startswith(_HACIA):
        return f"{acceso}>{destino(acceso, giro)}"
    n = ACCESOS.index(acceso) + 1
    return {DIRECTO: f"{n}", IZQUIERDA: f"{n + 4}", DERECHA: f"9({n})", GIRO_U: f"10({n})"}[giro]


def codigo_flujo(acceso: str, giro: str, tipo: str = MIXTO) -> str:
    """Código de la corriente de un tipo de carril, por ejemplo ``"1 BRT"``."""
    cod = codigo(acceso, giro)
    return f"4{cod}" if tipo == BICI and ">" not in cod else cod + _SUFIJO[tipo]


ENTRADA, SALIDA, CANAL, CICLO = "entrada", "salida", "canal", "ciclo"  # qué cruza una parte de la cebra


def opuesto(acceso: str) -> str:
    return SENTIDO_HORARIO[(SENTIDO_HORARIO.index(acceso) + 4) % 8]


def codigo_peatonal(acceso: str, parte: str = ENTRADA) -> str:
    """Código de quien cruza un acceso a pie o, si `parte` es CICLO, en bicicleta junto a la cebra."""
    if parte == CICLO:
        i = SENTIDO_HORARIO.index(acceso)
        lados = sorted(TODOS_LOS_ACCESOS.index(SENTIDO_HORARIO[(i + k) % 8]) + 1 for k in (2, 6))
        return f"4{lados[0]}-4{lados[1]} ({acceso})"
    n = TODOS_LOS_ACCESOS.index(opuesto(acceso) if parte == SALIDA else acceso) + 1
    return {ENTRADA: "2", SALIDA: "3", CANAL: "29"}[parte] + str(n)


CODIGOS_VEHICULARES = {codigo(a, g): (a, g) for a in ACCESOS for g in GIROS}
# Acceso que cruza cada código, a pie o en bicicleta
CODIGOS_PEATONALES = {codigo_peatonal(a, p): a for p in (ENTRADA, SALIDA, CANAL, CICLO) for a in TODOS_LOS_ACCESOS}
CRUCES_BICI = frozenset(codigo_peatonal(a, CICLO) for a in TODOS_LOS_ACCESOS)


def clave_orden(cod: str) -> tuple[int, int]:
    """Ordena 1, 2, ..., 8, 9(1), ..., 10(4), 21, ..., 41, ..., y al final los de las diagonales."""
    cod = cod.partition(" ")[0]
    if ">" in cod:
        a, b = (TODOS_LOS_ACCESOS.index(x) for x in cod.split(">"))
        return 1000 + a, b
    base, _, resto = cod.partition("(")
    return int(base), int(resto.rstrip(")") or 0)


def nombre_grupo(codigos) -> str:
    """Nombre de un grupo semafórico, p. ej. ``1-9(1)`` para directo y derecha del Norte."""
    partes = [c.partition(" ") for c in sorted(codigos, key=clave_orden)]
    textos: list[str] = []
    origen = None
    for cod, _, _ in partes:  # "N>NE" y "N>SE" se abrevian "N>NE·SE"
        a, flecha, b = cod.partition(">")
        if flecha and a == origen:
            textos[-1] += f"·{b}"
        else:
            textos.append(cod)
        origen = a if flecha else None
    return "-".join(textos) + "".join(partes[-1][1:])
