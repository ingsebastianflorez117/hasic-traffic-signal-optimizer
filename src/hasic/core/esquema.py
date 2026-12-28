"""Formato JSON 2.0 del editor geométrico y su conversión al modelo de cálculo.

El documento JSON es la única fuente de verdad: el editor lo modifica, y de él salen tanto el dibujo
como el cálculo. `leer` lo valida y completa los valores que falten; `a_interseccion` lo convierte.
El esquema campo por campo está en docs/esquema_json_v2.md.

Los ángulos son los del plano cartesiano: 0° al este y en sentido antihorario, así que el acceso
Norte de un cruce recto está a 90°. Las coordenadas van en metros, x al este y al norte.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import fields, replace

from .codificacion import (
    ACCESOS,
    BICI,
    BRT,
    GIRO_U,
    MIXTO,
    RUMBO_ESTANDAR,
    SENTIDO_HORARIO,
    TIPOS_CARRIL,
    TODOS_LOS_ACCESOS,
    clase_giro,
    codigo,
    destino,
    giros_de,
)
from .conflictos import PERMITIDO, PuntoConflicto, clasificar
from .geometria import Geometria
from .modelo import (
    LARGO_TRAMO,
    Acceso,
    Carril,
    Cebra,
    ErrorDeDatos,
    Interseccion,
    Isla,
    Parametros,
    Volumen,
)

VERSION = "2.0"
ANCHO_USUAL = {MIXTO: 3.3, BRT: 3.5, BICI: 1.5}
MAX_ACCESOS = 6  # por omisión; `max_accesses` lo cambia hasta los 8 que tienen código
CLASES_ISLA = ("island", "separator", "refuge")
FORMAS_ISLA = ("rectangle", "ogive", "triangle", "circle", "polygon")
TIPO_PUNTO = {"cruce": "X", "convergencia": "M", "proximidad": "proximity", "peatonal": "ped"}
_VOLUMEN = {"cars": "livianos", "buses": "buses", "trucks": "camiones", "motorcycles": "motos",
            "bicycles": "bicicletas", "phf": "fhp"}
_PARAMETROS = {f.name: f.type for f in fields(Parametros)}
USUALES = Parametros(max_fases=6)  # con carriles BRT y bici, cinco fases suelen no alcanzar
_POSITIVOS = ("v_", "saturacion", "desaceleracion", "eq_", "ciclo", "factor", "max_fases")
_FALTA = object()

Lector = Callable[[object, str], object]


# --- validación -----------------------------------------------------------------------
def _error(ruta: str, texto: str):
    raise ErrorDeDatos(f"{ruta or 'El documento'}: {texto}")


def _num(minimo: float, maximo: float, omision=_FALTA, nulo=False) -> Lector:
    def leer(v, ruta):
        if v is _FALTA:
            v = omision
        if v is None and nulo:
            return None
        if v is _FALTA:
            _error(ruta, "falta este dato.")
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            _error(ruta, "debe ser un número.")
        if not minimo <= v <= maximo:
            _error(ruta, f"debe estar entre {minimo:g} y {maximo:g}.")
        return int(v) if v == int(v) else v
    return leer


def _bool(omision: bool) -> Lector:
    def leer(v, ruta):
        v = omision if v is _FALTA else v
        return v if isinstance(v, bool) else _error(ruta, "debe ser true o false.")
    return leer


def _texto(omision: str = "", opciones=None) -> Lector:
    def leer(v, ruta):
        v = omision if v is _FALTA else v
        if v is _FALTA:
            _error(ruta, "falta este dato.")
        if not isinstance(v, str):
            _error(ruta, "debe ser un texto.")
        if opciones and v not in opciones:
            _error(ruta, f"debe ser uno de: {', '.join(opciones)}.")
        return v
    return leer


def _lista(lector: Lector, minimo=0, maximo=100) -> Lector:
    def leer(v, ruta):
        v = [] if v is _FALTA else v
        if not isinstance(v, list):
            _error(ruta, "debe ser una lista.")
        if not minimo <= len(v) <= maximo:
            _error(ruta, f"debe tener entre {minimo} y {maximo} elementos.")
        return [lector(x, f"{ruta}[{i}]") for i, x in enumerate(v)]
    return leer


def _objeto(campos: dict[str, Lector]) -> Lector:
    def leer(v, ruta):
        v = {} if v is _FALTA else v
        if not isinstance(v, dict):
            _error(ruta, "debe ser un objeto.")
        if sobran := set(v) - set(campos):
            _error(ruta, f"campos desconocidos: {', '.join(sorted(map(str, sobran)))}.")
        prefijo = f"{ruta}." if ruta else ""
        return {k: lector(v.get(k, _FALTA), prefijo + k) for k, lector in campos.items()}
    return leer


def _libre(tipo, omision) -> Lector:
    """Se conserva sin interpretar: es de la Fase 2."""
    def leer(v, ruta):
        v = omision() if v is _FALTA else v
        return v if isinstance(v, tipo) else _error(ruta, "no tiene el tipo esperado.")
    return leer


def _por_movimiento(campos: dict[str, Lector]) -> Lector:
    lector = _objeto(campos)

    def leer(v, ruta):
        v = {} if v is _FALTA else v
        if not isinstance(v, dict):
            _error(ruta, "debe ser un objeto.")
        return {k: lector(x, f"{ruta}.{k}") for k, x in v.items()}
    return leer


def _parametros(v, ruta):
    v = {} if v is _FALTA else v
    if not isinstance(v, dict):
        _error(ruta, "debe ser un objeto.")
    for k, x in v.items():
        tipo = _PARAMETROS.get(k)
        if tipo is None:
            _error(f"{ruta}.{k}", "no existe ese parámetro.")
        ok = {"bool": isinstance(x, bool), "str": isinstance(x, str)}.get(
            tipo, isinstance(x, (int, float)) and not isinstance(x, bool))
        if not ok:
            _error(f"{ruta}.{k}", "no tiene el tipo esperado.")
        if isinstance(x, (int, float)) and (x < 0 or (x == 0 and k.startswith(_POSITIVOS))):
            _error(f"{ruta}.{k}", "debe ser mayor que cero.")
    return {k: x for k, x in v.items() if x != getattr(USUALES, k)}


_conteo, _fhp = _num(0, 1e5, 0), _num(0.05, 1, 1)
_LANE = _objeto({
    "index": _num(0, 50, 0), "direction": _texto("in", ("in", "out")),
    "width_m": _num(0.8, 8, 3.3), "type": _texto(MIXTO, TIPOS_CARRIL),
    "movements": _lista(_texto()),
})
_ACCESS = _objeto({
    "id": _texto(_FALTA, TODOS_LOS_ACCESOS),
    "angle_deg": _num(-360, 360),
    "length_m": _num(15, 500, LARGO_TRAMO),
    "speed_kmh": _num(5, 120, 50),
    "grade_pct": _num(-15, 15, 0),
    "corner_radius_m": _num(0, 40, 6),
    "lanes": _lista(_LANE, maximo=24),
    "crosswalk": _objeto({
        "enabled": _bool(True), "width_m": _num(0.5, 15, 2), "length_m": _num(1, 120, None, True),
        "offset_m": _num(0, 30, 2), "pedestrians_per_hour": _conteo,
        "signal_faces": _num(0, 8, 2),
    }),
    "splitter_island": _objeto({
        "enabled": _bool(False), "length_m": _num(0.5, 500, 8), "width_m": _num(0.2, 30, 2),
        "refuge": _bool(True), "shape": _texto("rectangle", ("rectangle", "ogive")),
        "station_m": _num(-100, 500, None, True), "lateral_m": _num(-50, 50, 0),
        "angle_deg": _num(-360, 360, 0), "radius_m": _num(0, 30, 0),
        "median_width_m": _num(0, 60, None, True),
    }),
    "stop_line": _objeto({"offset_m": _num(0, 30, 1.2), "width_m": _num(0.1, 1, 0.5)}),
    "signals": _objeto({"faces": _num(0, 8, 2), "sp23_m": _num(0, 500, 80, True)}),
    "volumes": _objeto({
        "vehicle": _por_movimiento({k: _conteo for k in list(_VOLUMEN)[:-1]} | {"phf": _fhp}),
        "brt": _por_movimiento({"buses": _conteo, "phf": _fhp}),
        "bici": _por_movimiento({"bicycles": _conteo, "phf": _fhp}),
    }),
})
def _acceso_o_nulo(v, ruta):
    return None if v is _FALTA or v is None else _texto("", TODOS_LOS_ACCESOS)(v, ruta)


_ISLAND = _objeto({
    "id": _texto(), "kind": _texto("island", CLASES_ISLA), "shape": _texto("", ("", *FORMAS_ISLA)),
    "access": _acceso_o_nulo, "station_m": _num(-100, 500, None, True),
    "lateral_m": _num(-50, 50, 0, True), "x_m": _num(-500, 500, 0, True),
    "y_m": _num(-500, 500, 0, True), "length_m": _num(0.2, 500, 4), "width_m": _num(0.2, 60, 2),
    "angle_deg": _num(-360, 360, 0), "radius_m": _num(0, 60, 0),
    "vertices": _lista(_lista(_num(-500, 500), 2, 2), 0, 40),
})
_INTERSECTION = _objeto({
    "id": _texto("I1"), "type": _texto("orthogonal"), "level": _num(-10, 10, 0),
    "max_accesses": _num(2, len(TODOS_LOS_ACCESOS), MAX_ACCESOS),
    "accesses": _lista(_ACCESS, 1, len(TODOS_LOS_ACCESOS)), "islands": _lista(_ISLAND), "conflicts": _libre(list, list),
    "signs": _objeto({"keep_clear": _bool(False), "sr47": _bool(False)}),
    "parameters": _parametros,
})
_DOCUMENT = _objeto({
    "project": _objeto({
        "name": _texto("Intersección sin nombre"), "version": _texto(VERSION), "city": _texto(),
        "analyst": _texto(), "date": _texto(), "period": _texto(), "notes": _texto(),
    }),
    "intersections": _libre(list, list),
    "connections": _libre(list, list),
})


def normalizar(datos) -> dict:
    """Valida el documento, completa lo que falte y numera los carriles de cada sentido.

    Solo se interpreta la primera intersección. Las demás y `connections` se conservan intactas.
    """
    doc = _DOCUMENT(datos, "")
    if doc["project"]["version"] != VERSION:
        _error("project.version", f"esta aplicación lee la versión {VERSION}.")
    if not doc["intersections"]:
        _error("intersections", "debe tener al menos una intersección.")
    inter = _INTERSECTION(doc["intersections"][0], "intersections[0]")
    inter["conflicts"] = []  # es un resultado: se vuelve a calcular
    doc["intersections"] = [inter, *doc["intersections"][1:]]
    ids = [a["id"] for a in inter["accesses"]]
    if len(set(ids)) < len(ids):
        _error("accesses", "hay dos accesos con el mismo id.")
    if len(ids) > inter["max_accesses"]:
        _error("accesses", f"hay {len(ids)} accesos y el máximo configurado es "
               f"{inter['max_accesses']:g}. Amplíe max_accesses, hasta 8.")
    for a in inter["accesses"]:
        _normalizar_acceso(a)
    if not orden_valido({a["id"]: a["angle_deg"] for a in inter["accesses"]}):
        _error("accesses", "en sentido horario, los accesos deben ir en el orden N, NE, E, SE, S, SO, O, NO, porque "
               "de él dependen los códigos de los giros.")
    for i, isla in enumerate(inter["islands"], 1):
        isla["id"] = isla["id"] or f"IS{i}"
        _normalizar_isla(isla, ids)
    return doc


def _normalizar_isla(isla: dict, accesos: list[str]) -> None:
    """Deja solo los campos de posición que usa la isla, para que no haya datos contradictorios."""
    lugar = f"Isla {isla['id']}"
    isla["shape"] = isla["shape"] or ("polygon" if isla["vertices"] else "rectangle")
    if isla["shape"] == "polygon":
        if len(isla["vertices"]) < 3:
            _error(lugar, "un polígono necesita al menos tres vértices.")
        sobran = set(isla) - {"id", "kind", "shape", "vertices"}
    else:
        if isla["access"] and isla["access"] not in accesos:
            _error(lugar, f"no existe el acceso {isla['access']}.")
        if isla["shape"] == "circle" and isla["radius_m"] < 0.1:
            _error(lugar, "un círculo necesita radius_m.")
        sobran = {"vertices", *(("x_m", "y_m") if isla["access"] else ("station_m", "lateral_m"))}
        for campo in {"lateral_m", "x_m", "y_m"} - sobran:
            isla[campo] = isla[campo] or 0
    for campo in sobran:
        del isla[campo]


def _normalizar_acceso(a: dict) -> None:
    lugar, validos = f"Acceso {a['id']}", {codigo(a["id"], g) for g in giros_de(a["id"])}
    carriles = []
    for sentido in ("in", "out"):
        lista = sorted((c for c in a["lanes"] if c["direction"] == sentido),
                       key=lambda c: c["index"])
        for i, c in enumerate(lista):
            c["index"] = i
            if ajenos := [m for m in c["movements"] if m not in validos]:
                _error(lugar, f"el carril {i} tiene movimientos que no son de este acceso: "
                       f"{', '.join(ajenos)}. Los suyos son {', '.join(sorted(validos))}.")
            c["movements"] = [] if sentido == "out" else [
                codigo(a["id"], g) for g in giros_de(a["id"]) if codigo(a["id"], g) in c["movements"]]
        carriles += lista
    if not carriles:
        _error(lugar, "no tiene carriles.")
    a["lanes"] = carriles
    for usuario, movimientos in a["volumes"].items():
        if ajenos := set(movimientos) - validos:
            _error(f"{lugar}, volumes.{usuario}",
                   f"movimientos que no son de este acceso: {', '.join(sorted(ajenos))}.")


def orden_valido(angulos: dict[str, float]) -> bool:
    """Los accesos conservan el orden N, NE, E... NO al recorrerlos en sentido horario."""
    presentes = [a for a in SENTIDO_HORARIO if a in angulos]
    if len(presentes) < 3:
        return True
    actual = sorted(presentes, key=lambda a: (angulos[presentes[0]] - angulos[a]) % 360)
    return actual == presentes


def leer(texto: str) -> dict:
    """Documento listo para editar a partir del texto de un archivo."""
    try:
        datos = json.loads(texto)
    except (json.JSONDecodeError, RecursionError) as e:
        raise ErrorDeDatos(f"El archivo no es un JSON válido: {e}") from e
    doc = normalizar(datos)
    completar_salidas(doc)
    return doc


def completar_salidas(doc: dict) -> bool:
    """Si ningún acceso define carriles de salida, supone los mismos tipos de los de entrada."""
    accesos = doc["intersections"][0]["accesses"]
    if any(c["direction"] == "out" for a in accesos for c in a["lanes"]):
        return False
    for a in accesos:
        vistos = {c["type"]: c["width_m"] for c in reversed(a["lanes"])}
        orden = dict.fromkeys(c["type"] for c in a["lanes"])
        a["lanes"] += [carril(t, "out", i, ancho=vistos[t]) for i, t in enumerate(orden)]
    return True


# --- creación -----------------------------------------------------------------------------
def carril(tipo=MIXTO, sentido="in", indice=0, movimientos=(), ancho=None) -> dict:
    return {"index": indice, "direction": sentido, "width_m": ancho or ANCHO_USUAL[tipo],
            "type": tipo, "movements": list(movimientos)}


def acceso_nuevo(a: str, angulo: float) -> dict:
    """Un carril mixto por sentido, con todos los movimientos hacia los accesos principales."""
    movimientos = [codigo(a, g) for g in giros_de(a)
                   if clase_giro(a, g) != GIRO_U and destino(a, g) in ACCESOS]
    return _ACCESS({"id": a, "angle_deg": angulo,
                    "lanes": [carril(movimientos=movimientos), carril(sentido="out")]}, a)


def documento_nuevo() -> dict:
    accesos = [acceso_nuevo(a, angulo_de(RUMBO_ESTANDAR[a])) for a in ACCESOS]
    return normalizar({"intersections": [{"accesses": accesos}]})


def rumbo_de(angulo: float) -> float:
    return (90.0 - angulo) % 360


def angulo_de(rumbo: float) -> float:
    return (90.0 - rumbo) % 360


# --- conversión -----------------------------------------------------------------------------
def a_interseccion(doc: dict) -> Interseccion:
    """Modelo de cálculo que corresponde al documento."""
    p, i = doc["project"], doc["intersections"][0]
    por_id = {a["id"]: a for a in i["accesses"]}
    return Interseccion(
        nombre=p["name"], ciudad=p["city"], analista=p["analyst"], fecha=p["date"],
        periodo=p["period"], notas=p["notes"],
        demarcacion_no_bloquear=i["signs"]["keep_clear"], senal_sr47=i["signs"]["sr47"],
        accesos={a: _acceso(por_id[a]) for a in TODOS_LOS_ACCESOS if a in por_id},
        islas=[*map(_isla, i["islands"]), *map(_separador, filter(tiene_separador, i["accesses"]))],
        parametros=replace(USUALES, **i["parameters"]), complejo=True,
    )


def _acceso(a: dict) -> Acceso:
    giro_de = {codigo(a["id"], g): g for g in giros_de(a["id"])}
    carriles = {s: [Carril(c["width_m"], [giro_de[m] for m in c["movements"]], c["type"])
                    for c in a["lanes"] if c["direction"] == s] for s in ("in", "out")}
    cebra, sep = a["crosswalk"], a["splitter_island"]
    centro = sep["width_m"] if sep["median_width_m"] is None else sep["median_width_m"]

    def volumenes(usuario):
        return {giro_de[m]: Volumen(**{_VOLUMEN[k]: x for k, x in v.items()})
                for m, v in a["volumes"][usuario].items()}

    return Acceso(
        rumbo=rumbo_de(a["angle_deg"]), carriles=carriles["in"], salidas=carriles["out"],
        carriles_salida=len(carriles["out"]), largo=a["length_m"],
        separador=centro if sep["enabled"] else 0.0, separador_dibujado=sep["enabled"],
        radio_esquina=a["corner_radius_m"], velocidad=a["speed_kmh"], pendiente=a["grade_pct"],
        volumenes=volumenes("vehicle"), volumenes_brt=volumenes("brt"),
        volumenes_bici=volumenes("bici"),
        cebra=Cebra(
            cebra["enabled"], cebra["width_m"], cebra["length_m"], cebra["offset_m"],
            cebra["pedestrians_per_hour"], False, cebra["signal_faces"],
        ),
        distancia_detencion=a["stop_line"]["offset_m"],
        ancho_linea_detencion=a["stop_line"]["width_m"],
        caras_semaforo=a["signals"]["faces"], distancia_sp23=a["signals"]["sp23_m"],
    )


def _isla(x: dict) -> Isla:
    if x["shape"] == "polygon":
        xs, ys = zip(*x["vertices"])
        return Isla(sum(xs) / len(xs), sum(ys) / len(ys), forma="polygon", vertices=x["vertices"],
                    clase=x["kind"], nombre=x["id"])
    circulo = x["shape"] == "circle"
    return Isla(
        x.get("x_m", 0.0), x.get("y_m", 0.0), 2 * x["radius_m"] if circulo else x["length_m"],
        2 * x["radius_m"] if circulo else x["width_m"], x["angle_deg"], x["shape"], clase=x["kind"],
        nombre=x["id"], acceso=x["access"] or "", estacion=x.get("station_m"),
        lateral=x.get("lateral_m", 0.0), radio=x["radius_m"],
    )


def tiene_separador(a: dict) -> bool:
    """El separador solo existe entre las dos calzadas de un acceso de doble sentido."""
    return a["splitter_island"]["enabled"] and len({c["direction"] for c in a["lanes"]}) == 2


def _separador(a: dict) -> Isla:
    s = a["splitter_island"]
    return Isla(
        largo=s["length_m"], ancho=s["width_m"], rotacion=s["angle_deg"], forma=s["shape"],
        clase="refuge" if s["refuge"] else "separator", nombre=f"Separador {a['id']}",
        acceso=a["id"], estacion=s["station_m"], lateral=s["lateral_m"], radio=s["radius_m"],
    )


# --- resultado que se escribe en el archivo ---------------------------------------------------
def conflictos_a_json(geo: Geometria, puntos: list[PuntoConflicto]) -> list[dict]:
    """Contenido de `conflicts`: una entrada por punto, con movimiento y usuario de cada corriente."""
    salida = []
    for p in puntos:
        ta, tb = p.tray_a, p.tray_b
        ua, ub = p.usuarios
        a = {"movement": codigo(ta.acceso, ta.giro), "user": ua, "access": ta.acceso,
             "lane": ta.carril}
        b = {"movement": codigo(tb.acceso, tb.giro), "user": ub, "access": tb.acceso,
             "lane": tb.carril} if tb else {"movement": p.b, "user": ub}
        salida.append({
            "type": TIPO_PUNTO[p.tipo], "a": a, "b": b, "x_m": round(p.x, 2), "y_m": round(p.y, 2),
            "treatment": "yield" if clasificar(geo, p) == PERMITIDO else "separate_phases",
        })
    return salida


def movimiento_hacia(a: str, b: str) -> str | None:
    """Giro que lleva del acceso `a` al `b`."""
    return next((g for g in giros_de(a) if destino(a, g) == b), None)

