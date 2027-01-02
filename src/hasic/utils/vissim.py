"""Archivo de programa de señales .sig de PTV Vissim, para control de tiempo fijo.

Se escribe uno nuevo con los grupos, los programas y los entretiempos de HASIC, o se completa uno que ya
exista: conserva sus grupos y programas, recibe la matriz de entretiempos y se revisan sus tiempos contra ella.

Convenciones de Vissim, en milisegundos: `display="3"` marca el inicio del verde y `display="1"` el inicio del
rojo. Los estados de duración fija van antes: el amarillo o el verde intermitente, antes del rojo, y el rojo y
amarillo, antes del verde. El entretiempo va del fin del verde de quien despeja al inicio del verde de quien entra.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from ..core.codificacion import ACCESOS, BRT, DIRECTO, MIXTO, clase_giro, codigo
from ..core.conflictos import CICLO, ENTRADA, INCOMPATIBLE, SALIDA
from ..core.modelo import ErrorDeDatos
from .planta import INTERMITENTE, amarillo_de

VEHICULAR, PEATONAL = "3", "6"  # secuencias: rojo, rojo y amarillo, verde, amarillo; rojo, verde, intermitente
ROJO_AMARILLO = 2  # s, el que usan los .sig de la SDM
AMARILLO_USUAL = 3
_ESTADOS = (
    ("1", "Red", "RED", (("MINUS", "#FF0000", "true"),)),
    ("2", "Red/Amber", "REDAMBER", (("FRAME", "#CCCC00", "true"), ("SLASH", "#CC0000", "false"), ("MINUS", "#CC0000", "false"))),
    ("3", "Green", "GREEN", (("FRAME", "#00CC00", "true"), ("SOLID", "#00CC00", "false"))),
    ("4", "Amber", "AMBER", (("FRAME", "#CCCC00", "true"), ("SLASH", "#CCCC00", "false"))),
    ("5", "Flashing Green", "FLASHING_GREEN", (("FRAME", "#00CC00", "true"), ("SECONDS", "#00CC00", "true"))),
)
_SECUENCIAS = (
    (VEHICULAR, "Red-Red/Amber-Green-Amber", (("1", "false", "true", 1), ("2", "true", "true", 1),
                                            ("3", "false", "false", 5), ("4", "true", "true", 3))),
    (PEATONAL, "Red-Green-Flashing Green", (("1", "false", "true", 1), ("3", "false", "false", 5),
                                           ("5", "true", "false", 4))),
)


@dataclass
class GrupoSig:
    """Grupo de señales de Vissim y los grupos de HASIC que representa."""

    id: str
    nombre: str
    propio: int | None = None  # grupo de HASIC con el mismo código
    otros: list[int] = field(default_factory=list)  # los que el .sig lleva con él, como la izquierda con el directo

    @property
    def grupos(self) -> list[int]:
        return ([] if self.propio is None else [self.propio]) + self.otros


@dataclass
class Revision:
    """Resultado de comparar un .sig con el cálculo."""

    grupos: list[GrupoSig]
    sueltos: list[int]  # grupos de HASIC que el .sig no tiene
    filas: list[list]  # programa, grupos, tema, tiene, necesita

    @property
    def ajenos(self) -> list[str]:
        """Grupos del .sig que no están en esta intersección: otro nodo, señales sonoras o de protección."""
        return [g.nombre for g in self.grupos if g.propio is None]


def codigo_corto(codigo: str) -> str:
    """Código como lo escribe la SDM: 9(1) es 91 y el del BRT termina en B."""
    brt = codigo.endswith(" BRT")
    return re.sub(r"[()\s]", "", codigo.removesuffix(" BRT")) + ("B" if brt else "")


def _con_semaforo(res) -> list[int]:
    return [i for i, g in enumerate(res.grupos) if g.semaforo]


def _codigos(res) -> dict[int, list[str]]:
    """Códigos cortos de cada grupo. El mixto termina en A si hay un BRT con el mismo movimiento."""
    todos = {i: [codigo_corto(c) for c in res.grupos[i].codigos] for i in _con_semaforo(res)}
    brt = {c for lista in todos.values() for c in lista}
    for i, lista in todos.items():
        if res.grupos[i].parte == CICLO:  # la SDM da un grupo a cada sentido: 41 y 42
            lista += res.grupos[i].codigos[0].split(" ")[0].split("-")
    return {i: [c + "A" if c + "B" in brt else c for c in lista] for i, lista in todos.items()}


def grupos_nuevos(res) -> list[GrupoSig]:
    """Un grupo de señales por cada grupo de HASIC, primero los vehiculares y luego los peatonales por código."""
    lista, usados = [], set()
    codigos = _codigos(res)
    for i in sorted(codigos, key=lambda i: (res.grupos[i].peatonal, codigos[i][0] if res.grupos[i].peatonal else "")):
        base = nombre = codigos[i][0]
        for letra in "CDEFG":
            if nombre in usados:
                nombre = base + letra
        usados.add(nombre)
        lista.append(GrupoSig(str(len(lista) + 1), nombre, i))
    return lista


# --- tiempos -------------------------------------------------------------------------
def _entretiempo(res, a: list[int], b: list[int]) -> float:
    """El mayor entre los grupos que no pueden tener verde a la vez. Los que ceden el paso no llevan entretiempo."""
    valores = [float(res.entretiempos[i, j]) for i in a for j in b
               if res.datos.conflictos[i, j] == INCOMPATIBLE and not math.isnan(res.entretiempos[i, j])]
    return max(valores, default=math.nan)


def fijos(res, i: int, plan=None) -> tuple[int, int]:
    """Segundos de (amarillo o intermitente, rojo y amarillo) del grupo."""
    if res.grupos[i].peatonal:
        return INTERMITENTE, 0
    am = int(round(amarillo_de(plan, res, i))) or AMARILLO_USUAL
    libres = [v - am for v in res.entretiempos[:, i] if not math.isnan(v)]
    pedido = int(res.inter.parametros.rojo_amarillo) or ROJO_AMARILLO
    return am, int(max(1, min([pedido, *libres])))


def ventana(plan, i: int, cola: int) -> tuple[int, int, int]:
    """(inicio del verde, inicio del rojo, ciclo) en segundos. El verde del peatón incluye su intermitente."""
    ciclo = int(round(plan.ciclo))
    ini, dur = plan.ventanas[i]
    ini, dur = int(round(ini)), int(round(dur))
    return ini % ciclo, (ini + dur + cola) % ciclo, ciclo


def siempre_verde(plan, i: int) -> bool:
    return plan.ventanas[i][1] >= plan.ciclo


def tiempos(res, plan, i: int) -> tuple[int, int]:
    """Inicio del verde y del rojo. Un grupo sin conflictos queda con 1 s de rojo por ciclo: la secuencia lo exige."""
    am, ra = fijos(res, i, plan)
    peatonal = res.grupos[i].peatonal
    if siempre_verde(plan, i):
        return ra, int(round(plan.ciclo)) - 1
    ini, rojo, _ = ventana(plan, i, 0 if peatonal else am)
    return ini, rojo


# --- escritura -----------------------------------------------------------------------
def _ms(s) -> str:
    return str(int(round(float(s) * 1000)))


def _hijo(padre, etiqueta, **atributos):
    return ET.SubElement(padre, etiqueta, {k: str(v) for k, v in atributos.items()})


def _raiz(res) -> ET.Element:
    numero = re.match(r"\s*(\d{1,9})\b", res.inter.nombre)
    sc = ET.Element("sc", {
        "version": "202001", "id": numero[1] if numero else "1", "name": res.inter.nombre, "frequency": "1", "steps": "0",
        "defaultIntergreenMatrix": "0", "interstagesUsingMinDurations": "true", "checkSum": "0"})
    estados = _hijo(sc, "signaldisplays")
    for id_, nombre, estado, patrones in _ESTADOS:
        caja = _hijo(_hijo(estados, "display", id=id_, name=nombre, state=estado), "patterns")
        for patron, color, grueso in patrones:
            _hijo(caja, "pattern", pattern=patron, color=color, isBold=grueso)
    secuencias = _hijo(sc, "signalsequences")
    for id_, nombre, pasos in _SECUENCIAS:
        caja = _hijo(secuencias, "signalsequence", id=id_, name=nombre)
        for estado, fijo, cerrado, dura in pasos:
            _hijo(caja, "state", display=estado, isFixedDuration=fijo, isClosed=cerrado, defaultDuration=_ms(dura))
    for parte in ("sgs", "intergreenmatrices", "progs", "stages", "interstageProgs", "stageProgs", "dailyProgLists"):
        _hijo(sc, parte)
    return sc


def _agregar_grupo(res, sc, g: GrupoSig) -> None:
    i = g.propio
    peatonal = res.grupos[i].peatonal
    am, ra = fijos(res, i)
    caja = _hijo(sc.find("sgs"), "sg", id=g.id, name=g.nombre, defaultSignalSequence=PEATONAL if peatonal else VEHICULAR)
    caja = _hijo(caja, "defaultDurations")
    minimo = float(res.datos.verde_min[i])
    pasos = [("1", 1), ("3", minimo - am), ("5", am)] if peatonal else [("1", 1), ("2", ra), ("3", minimo), ("4", am)]
    for estado, dura in pasos:
        _hijo(caja, "defaultDuration", display=estado, duration=_ms(max(1, dura)))


def _agregar_matriz(res, sc, lista: list[GrupoSig], nombre: str, juntos: bool) -> str:
    cajas = sc.find("intergreenmatrices")
    id_ = str(max((int(m.get("id")) for m in cajas), default=0) + 1)
    caja = _hijo(cajas, "intergreenmatrix", id=id_, name=nombre)
    for a in lista:
        for b in lista:
            if a is not b and a.grupos and b.grupos:
                pares = (a.grupos, b.grupos) if juntos else ([a.propio], [b.propio])
                v = _entretiempo(res, *pares)
                if not math.isnan(v):
                    _hijo(caja, "intergreen", clearingsg=a.id, enteringsg=b.id, value=_ms(v))
    return id_


def _agregar_programa(res, sc, lista, nombre: str, plan, matriz: str) -> None:
    cajas = sc.find("progs")
    id_ = max((int(p.get("id")) for p in cajas), default=0) + 1
    caja = _hijo(cajas, "prog", id=id_, cycletime=_ms(plan.ciclo), switchpoint=0, offset=0, intergreens=matriz,
                 fitness="0.000000", vehicleCount=0, name=nombre)
    caja = _hijo(caja, "sgs")
    for g in lista:
        peatonal = res.grupos[g.propio].peatonal
        am, ra = fijos(res, g.propio, plan)
        verde, rojo = tiempos(res, plan, g.propio)
        sg = _hijo(caja, "sg", sg_id=g.id, signal_sequence=PEATONAL if peatonal else VEHICULAR)
        ordenes = _hijo(sg, "cmds")
        for estado, inicio in (("3", verde), ("1", rojo)):
            _hijo(ordenes, "cmd", display=estado, begin=_ms(inicio))
        caja_fijos = _hijo(sg, "fixedstates")
        for estado, dura in ((("5", am),) if peatonal else (("4", am), ("2", ra))):
            _hijo(caja_fijos, "fixedstate", display=estado, duration=_ms(dura))


def _texto(sc) -> str:
    ET.indent(sc)
    cuerpo = ET.tostring(sc, encoding="unicode").replace("\n", "\r\n")
    return f'<?xml version="1.0" encoding="UTF-8"?>\r\n{cuerpo}\r\n'


def _planes(planes, elegido: int):
    """El plan elegido va primero: Vissim toma el programa 1 si no se le indica otro."""
    lista = [(n, ev.plan) for n, ev in planes if ev.plan.fases]
    if not lista:
        raise ErrorDeDatos("No hay un plan con semáforos para exportar.")
    return [lista[elegido], *lista[:elegido], *lista[elegido + 1:]]


def sig_nuevo(res, planes, elegido: int = 0) -> str:
    """Archivo .sig con los grupos de HASIC, su matriz y un programa por alternativa."""
    planes = _planes(planes, elegido)
    sc, lista = _raiz(res), grupos_nuevos(res)
    for g in lista:
        _agregar_grupo(res, sc, g)
    matriz = _agregar_matriz(res, sc, lista, "HASIC", False)
    sc.set("defaultIntergreenMatrix", matriz)
    for nombre, plan in planes:
        _agregar_programa(res, sc, lista, f"HASIC {nombre}", plan, matriz)
    return _texto(sc)


def exportar_sig(res, ruta: str, plan=None) -> None:
    """Guarda el .sig nuevo. `plan` es el que queda como programa 1; si falta, el recomendado."""
    planes = [(f"Alternativa {i}", ev) for i, ev in enumerate(res.planes, 1)]
    if res.existente:
        planes.append(("Plan existente", res.existente))
    elegido = next((i for i, (_, ev) in enumerate(planes) if ev is plan), 0)
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        f.write(sig_nuevo(res, planes, elegido))


# --- un .sig existente ---------------------------------------------------------------
def leer_sig(texto: str) -> ET.Element:
    try:
        sc = ET.fromstring(texto.lstrip("\ufeff").encode())
    except ET.ParseError as e:
        raise ErrorDeDatos(f"El archivo no es un .sig válido: {e}") from e
    if sc.tag != "sc" or any(sc.find(x) is None for x in ("sgs", "progs", "intergreenmatrices")):
        raise ErrorDeDatos("El archivo no es un .sig de tiempo fijo de Vissim.")
    return sc


def emparejar(res, sc) -> tuple[list[GrupoSig], list[int]]:
    """Relaciona los grupos del .sig con los de HASIC por su código. Devuelve también los de HASIC sin pareja."""
    codigos = _codigos(res)
    lista = [GrupoSig(s.get("id"), s.get("name", "")) for s in sc.find("sgs")]
    libres = dict(codigos)
    for posicion in (lambda c: c[:1], lambda c: c):  # primero por el código principal
        for g in lista:
            i = next((i for i, c in libres.items() if g.propio is None and g.nombre in posicion(c)), None)
            if i is not None:
                g.propio = i
                del libres[i]
    for g in lista:  # el .sig separa movimientos que aquí comparten carril, y por tanto grupo
        if g.propio is None:
            g.propio = next((i for i, c in codigos.items() if g.nombre in c), None)
    for g in lista:  # un acceso sin directo: el .sig llama 3 a lo que entra por el Oeste
        acceso = next((a for a in ACCESOS if codigo(a, DIRECTO) == g.nombre), None)
        suyos = [i for i in libres if res.grupos[i].acceso == acceso and not res.grupos[i].peatonal and res.grupos[i].tipo == MIXTO]
        if g.propio is None and suyos:
            g.propio, *g.otros = suyos
            for i in suyos:
                del libres[i]
    sueltos = []
    for i in libres:  # el .sig puede llevar la izquierda con el directo, y las dos mitades de una cebra juntas
        jefe = next((g for g in lista if g.propio is not None and _lo_lleva(res, g.propio, i)), None)
        if jefe:
            jefe.otros.append(i)
        else:
            sueltos.append(i)
    return lista, sueltos


def _lo_lleva(res, jefe: int, i: int) -> bool:
    a, b = res.grupos[jefe], res.grupos[i]
    if a.acceso != b.acceso or a.peatonal != b.peatonal or a.tipo != b.tipo or a.salida or b.salida:
        return False
    if a.peatonal:
        return {a.parte, b.parte} == {ENTRADA, SALIDA}
    return a.tipo in (MIXTO, BRT) and any(clase_giro(a.acceso, x) == DIRECTO for x in a.giros)


def _verdes(prog) -> dict[str, list[tuple[float, float]]]:
    """Verdes de cada grupo, en segundos: (inicio, duración hasta que empieza el amarillo o el rojo)."""
    ciclo, salida = float(prog.get("cycletime")), {}
    for sg in prog.find("sgs"):
        fijos = {f.get("display"): float(f.get("duration")) for f in sg.iter("fixedstate")}
        ordenes = sorted((float(c.get("begin")), c.get("display")) for c in sg.iter("cmd"))
        verdes = []
        for k, (t, estado) in enumerate(ordenes):
            siguiente = ordenes[(k + 1) % len(ordenes)]
            if estado == "3" and siguiente[1] != "3":
                verdes.append((t / 1000, ((siguiente[0] - t) % ciclo - fijos.get("4", 0)) / 1000))
        salida[sg.get("sg_id")] = verdes
    return salida


def revisar(res, sc) -> Revision:
    """Verde mínimo y entretiempo de cada programa del .sig, frente a los calculados por HASIC."""
    lista, sueltos = emparejar(res, sc)
    filas = []
    for prog in sc.find("progs"):
        ciclo, verdes = float(prog.get("cycletime")) / 1000, _verdes(prog)
        nombre = prog.get("name") or prog.get("id")
        for a in lista:
            if not a.grupos:
                continue
            minimo = max(float(res.datos.verde_min[i]) for i in a.grupos)
            for ini, dur in verdes.get(a.id, []):
                if dur < minimo - 1e-6:
                    filas.append([nombre, a.nombre, "Verde mínimo", dur, minimo])
                for b in lista:
                    z = _entretiempo(res, a.grupos, b.grupos) if b is not a and b.grupos else math.nan
                    otros = verdes.get(b.id, [])
                    if math.isnan(z) or not otros:
                        continue
                    if any((x - ini) % ciclo < dur or (ini - x) % ciclo < d for x, d in otros):
                        if int(a.id) < int(b.id):
                            filas.append([nombre, f"{a.nombre} y {b.nombre}", "Verdes a la vez", None, z])
                        continue
                    hueco = min((x - ini - dur) % ciclo for x, _ in otros)
                    if hueco < z - 1e-6:
                        filas.append([nombre, f"{a.nombre} → {b.nombre}", "Entretiempo", hueco, z])
    return Revision(lista, sueltos, filas)


def admite_plan(lista: list[GrupoSig], sueltos: list[int]) -> bool:
    """El plan de HASIC cabe en el .sig si cada grupo de uno es un grupo del otro."""
    return not sueltos and all(g.propio is not None and not g.otros for g in lista)


def sig_completado(res, texto: str, planes, elegido: int = 0) -> str:
    """El .sig recibido, con la matriz de entretiempos y, si todos sus grupos tienen pareja, el plan de HASIC."""
    planes = _planes(planes, elegido)
    sc = leer_sig(texto)
    lista, sueltos = emparejar(res, sc)
    con_pareja = [g for g in lista if g.grupos]
    if not con_pareja:
        raise ErrorDeDatos("Ningún grupo del .sig tiene el código de un grupo de esta intersección.")
    matriz = _agregar_matriz(res, sc, con_pareja, "HASIC", True)
    sc.set("defaultIntergreenMatrix", matriz)
    for prog in sc.find("progs"):
        prog.set("intergreens", matriz)
    if admite_plan(lista, sueltos):
        _agregar_programa(res, sc, lista, f"HASIC {planes[0][0]}", planes[0][1], matriz)
    return _texto(sc)
