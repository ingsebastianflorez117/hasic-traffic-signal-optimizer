"""Operaciones de edición de la geometría que comparten el dibujo y los formularios."""

from __future__ import annotations

from ..core.codificacion import GIROS, NOMBRE_GIRO, RUMBO_ESTANDAR, codigo, destino
from ..core.modelo import Acceso, Carril, Interseccion


def giros_posibles(inter: Interseccion, a: str) -> list[str]:
    """Movimientos cuyo acceso de salida existe y tiene carriles."""
    return [
        g
        for g in GIROS
        if destino(a, g) in inter.accesos and inter.accesos[destino(a, g)].carriles_salida > 0
    ]


def rotulo_giro(a: str, g: str) -> str:
    return f"{codigo(a, g)}  {NOMBRE_GIRO[g]} hacia {destino(a, g)}"


def limpiar(inter: Interseccion) -> None:
    """Quita movimientos sin salida y volúmenes de movimientos que ya no existen."""
    for a, acc in inter.accesos.items():
        posibles = giros_posibles(inter, a)
        for c in acc.carriles:
            c.giros = [g for g in c.giros if g in posibles]
        acc.carriles = [c for c in acc.carriles if c.giros]
        habilitados = acc.giros_habilitados()
        acc.volumenes = {g: v for g, v in acc.volumenes.items() if g in habilitados}


def agregar_carril(inter: Interseccion, a: str) -> bool:
    """Agrega un carril de entrada junto al andén. Devuelve False si no tiene salida."""
    acc, posibles = inter.accesos[a], giros_posibles(inter, a)
    if not posibles:
        return False
    if acc.carriles:
        ultimo = acc.carriles[-1]
        # El carril nuevo se queda con la derecha; el anterior conserva lo demás.
        if len(ultimo.giros) > 1 and "derecha" in ultimo.giros:
            ultimo.giros.remove("derecha")
            nuevo = ["derecha"]
            if "directo" in ultimo.giros:
                nuevo = ["directo", "derecha"]
        else:
            nuevo = [ultimo.giros[-1]]
        acc.carriles.append(Carril(ultimo.ancho, nuevo))
    else:
        acc.carriles.append(Carril(3.3, [g for g in posibles if g != "giro_u"] or posibles))
    return True


def quitar_carril(inter: Interseccion, a: str) -> None:
    """Quita el carril junto al andén y pasa sus movimientos al vecino."""
    acc = inter.accesos[a]
    if not acc.carriles:
        return
    quitado = acc.carriles.pop()
    if acc.carriles:
        vecino = acc.carriles[-1]
        vecino.giros = [g for g in GIROS if g in {*vecino.giros, *quitado.giros}]
    elif acc.carriles_salida == 0:
        acc.carriles.append(quitado)  # un acceso no puede quedar sin carriles
    limpiar(inter)


def cambiar_salidas(inter: Interseccion, a: str, n: int) -> None:
    acc = inter.accesos[a]
    acc.carriles_salida = max(0 if acc.carriles else 1, n)
    limpiar(inter)


def agregar_acceso(inter: Interseccion, a: str) -> None:
    inter.accesos[a] = Acceso(rumbo=RUMBO_ESTANDAR[a], carriles_salida=1)
    agregar_carril(inter, a)


def quitar_acceso(inter: Interseccion, a: str) -> None:
    if len(inter.accesos) > 2:
        del inter.accesos[a]
        limpiar(inter)


def alternar_giro(inter: Interseccion, a: str, i: int, g: str) -> None:
    """Activa o desactiva un movimiento en un carril; siempre queda al menos uno."""
    carril = inter.accesos[a].carriles[i]
    giros = {*carril.giros} ^ {g}
    if giros:
        carril.giros = [x for x in GIROS if x in giros]
        limpiar(inter)
