"""Editor geométrico: el JSON 2.0 es la única fuente del dibujo y del cálculo."""

import copy
import io
import json
from collections import Counter
from pathlib import Path

import openpyxl
import pytest

from hasic.core import esquema
from hasic.core.conflictos import INCOMPATIBLE, PERMITIDO, clasificar, puntos_de_conflicto
from hasic.core.geometria import Geometria
from hasic.core.modelo import ErrorDeDatos
from hasic.core.motor import calcular
from hasic.utils import tablas
from hasic.web.sesion_compleja import SesionCompleja

EJEMPLO = (Path(__file__).parent.parent / "data/v2/cruce_brt_bici.json").read_text(encoding="utf-8")
# Fragmento del requisito de la Fase 1A, con un solo acceso y sin carriles de salida.
MINIMO = {
    "project": {"name": "Prueba", "version": "2.0"},
    "intersections": [{
        "id": "I1", "type": "orthogonal", "level": 0,
        "accesses": [{
            "id": "N", "angle_deg": 90,
            "lanes": [
                {"index": 0, "width_m": 3.3, "type": "mixed", "movements": ["1", "5", "9(1)"]},
                {"index": 1, "width_m": 1.5, "type": "bici", "movements": ["1"]}],
            "crosswalk": {"width_m": 1.2, "length_m": 12.0},
            "splitter_island": {"enabled": True, "length_m": 8.0}}],
        "islands": [], "conflicts": []}],
    "connections": [],
}


@pytest.fixture
def doc():
    return esquema.leer(EJEMPLO)


@pytest.fixture
def sesion():
    return SesionCompleja(EJEMPLO)


def puntos(doc):
    geo = Geometria(esquema.a_interseccion(esquema.normalizar(copy.deepcopy(doc))))
    return geo, puntos_de_conflicto(geo)


def cuenta(doc):
    return Counter(p.tipo for p in puntos(doc)[1])


def acceso(doc, a="N"):
    return next(x for x in doc["intersections"][0]["accesses"] if x["id"] == a)


def resumen(sesion):
    r = json.loads(sesion.calcular())
    p = r["planes"][0]
    return r["cruces"], r["convergencias"], p["ciclo"], p


# --- prueba de aceptación ---------------------------------------------------------------
def test_aceptacion(sesion):
    x, m, ciclo, base = resumen(sesion)
    assert (x, m) == (84, 12) and 60 <= ciclo <= 200

    sesion.operar("tipo_carril", "N", "in", 0, "mixed")
    x_mixto, m_mixto, ciclo_mixto, _ = resumen(sesion)
    assert (x_mixto, m_mixto) != (x, m) and ciclo_mixto != ciclo
    sesion.historia(-1)
    assert resumen(sesion)[3] == base

    sesion.operar("girar", "N", 75)
    assert resumen(sesion)[:2] != (x, m)

    copia = SesionCompleja(sesion.documento())
    assert copia.estado() == SesionCompleja(sesion.documento()).estado()
    antes, despues = json.loads(sesion.estado()), json.loads(copia.estado())
    assert antes["formas"] == despues["formas"] and antes["inter"] == despues["inter"]
    assert sesion.calcular() == copia.calcular()
    assert copia.documento() == sesion.documento()


def test_seleccionar_no_cambia_el_json(sesion):
    antes = sesion.documento()
    sesion.seleccionar("E", "in", 1)
    sesion.fijar(json.dumps([[["intersections", 0, "accesses", 0, "length_m"], 45]]))
    assert sesion.documento() == antes


# --- esquema ------------------------------------------------------------------------------
def test_json_minimo_del_requisito():
    s = SesionCompleja(json.dumps(MINIMO))
    norte = acceso(s.doc)
    assert [(c["direction"], c["type"]) for c in norte["lanes"]] == [
        ("in", "mixed"), ("in", "bici"), ("out", "mixed"), ("out", "bici")]
    assert json.loads(s.estado())["formas"]
    for angulo in (0, 180, 280):
        s.operar("agregar_acceso", angulo)
    assert [x["id"] for x in s.doc["intersections"][0]["accesses"]] == ["N", "S", "O", "E"]
    assert resumen(s)[0] > 0


def test_conserva_lo_de_la_fase_2():
    datos = copy.deepcopy(MINIMO)
    datos["connections"] = [{"from": "I1", "to": "I2", "distance_m": 300}]
    datos["intersections"].append({"id": "I2", "lo que sea": 1})
    datos["intersections"][0]["level"] = -1
    guardado = json.loads(SesionCompleja(json.dumps(datos)).documento())
    assert guardado["connections"] == datos["connections"]
    assert guardado["intersections"][1] == datos["intersections"][1]
    assert guardado["intersections"][0]["level"] == -1


@pytest.mark.parametrize("ruta, valor, mensaje", [
    (("type",), "tram", "type"),
    (("width_m",), "ancho", "número"),
    (("width_m",), 0, "entre"),
    (("movements",), ["2"], "no son de este acceso"),
    (("color",), "rojo", "desconocidos"),
])
def test_rechaza_carriles_invalidos(doc, ruta, valor, mensaje):
    acceso(doc)["lanes"][0][ruta[0]] = valor
    with pytest.raises(ErrorDeDatos, match=mensaje):
        esquema.leer(json.dumps(doc))


def test_rechaza_documentos_invalidos(doc):
    for texto in ("{", "[]", "{}", '{"project": {"version": "3.0"}, "intersections": [{}]}'):
        with pytest.raises(ErrorDeDatos):
            esquema.leer(texto)
    acceso(doc)["angle_deg"], acceso(doc, "E")["angle_deg"] = 0, 90
    with pytest.raises(ErrorDeDatos, match="orden"):
        esquema.normalizar(doc)


def test_un_cambio_invalido_no_altera_el_documento(sesion):
    antes = sesion.documento()
    for cambio in (lambda: sesion.operar("girar", "N", 10),
                   lambda: sesion.fijar(json.dumps(
                       [[["intersections", 0, "accesses", 0, "length_m"], -5]]))):
        with pytest.raises(ErrorDeDatos):
            cambio()
        assert sesion.documento() == antes


# --- reglas de X y M ------------------------------------------------------------------------
def test_los_conflictos_guardados_no_se_leen(doc):
    esperado = json.loads(SesionCompleja(EJEMPLO).documento())["intersections"][0]["conflicts"]
    doc["intersections"][0]["conflicts"] = [{"type": "X", "inventado": True}]
    s = SesionCompleja(json.dumps(doc))
    assert json.loads(s.documento())["intersections"][0]["conflicts"] == esperado
    assert Counter(c["type"] for c in esperado)["X"] == 84
    assert {c[k]["user"] for c in esperado for k in "ab"} == {"vehicle", "brt", "bici", "ped"}


def test_cruce_solo_de_directos():
    """Dos calles de un carril por sentido, sin giros: cuatro cruces y ninguna convergencia."""
    doc = esquema.documento_nuevo()
    for a, m in zip("NSEO", ("1", "2", "4", "3")):
        acceso(doc, a)["lanes"][0]["movements"] = [m]
    assert cuenta(doc)["cruce"] == 4 and cuenta(doc)["convergencia"] == 0
    acceso(doc)["lanes"].insert(1, esquema.carril("brt", "in", 1, ["1"]))
    assert cuenta(doc)["cruce"] == 6  # el carril nuevo cruza los dos directos transversales


def test_izquierda_mixta_cruza_el_brt_de_su_acceso(doc):
    geo, lista = puntos(doc)
    pares = [p for p in lista if p.tipo == "cruce" and {p.a, p.b} == {"5", "1 BRT"}]
    assert len(pares) == 1 and clasificar(geo, pares[0]) == INCOMPATIBLE


def test_la_derecha_cede_a_la_bicicleta(doc):
    def tratamiento():
        geo, lista = puntos(doc)
        return {clasificar(geo, p) for p in lista
                if p.tipo == "cruce" and {p.a, p.b} == {"9(1)", "1 bici"}}

    assert tratamiento() == {PERMITIDO}
    doc["intersections"][0]["parameters"]["giro_con_bicicletas"] = False
    assert tratamiento() == {INCOMPATIBLE}


# --- islas, separadores y demanda ---------------------------------------------------------------
def peatones(doc):
    res = calcular(esquema.a_interseccion(esquema.normalizar(copy.deepcopy(doc))))
    return tablas.peatones(res)


def test_refugio_dibujado_divide_el_cruce(doc):
    antes = peatones(doc)
    # La cebra Norte va de y = 11 a 12, aproximadamente: el refugio la cubre junto al eje.
    doc["intersections"][0]["islands"] = [{
        "id": "R1", "kind": "refuge", "vertices": [[-1, 8], [1, 8], [1, 15], [-1, 15]]}]
    despues = peatones(doc)
    assert not despues.iloc[0].equals(antes.iloc[0])
    assert despues.iloc[1:].equals(antes.iloc[1:])


def test_volumen_brt_sin_carril_pasa_al_mixto(doc):
    from hasic.core.demanda import asignar_demanda

    acceso(doc)["lanes"][0]["type"] = "mixed"
    inter = esquema.a_interseccion(esquema.normalizar(doc))
    norte = {d.origen: d.carril for d in asignar_demanda(inter) if d.acceso == "N"}
    assert norte == {"mixed": "mixed", "brt": "mixed", "bici": "bici"}


# --- editor y exportación -------------------------------------------------------------------------
def test_arrastres_escriben_en_el_json(sesion):
    sesion.seleccionar("N")
    sesion.mover("rumbo", 0, 10, -40)
    assert acceso(sesion.doc)["angle_deg"] == 75
    sesion.ajuste(False)
    sesion.mover("rumbo", 0, 10, -40)
    assert acceso(sesion.doc)["angle_deg"] == 76
    sesion.operar("agregar_isla", 40, -40, "triangular")
    sesion.mover("vertice", 0, 35, -36)
    assert sesion.doc["intersections"][0]["islands"][0]["vertices"][0] == [35, 36]


def test_operaciones_de_carril(sesion):
    def entrada():
        return [(c["index"], c["type"]) for c in acceso(sesion.doc)["lanes"]
                if c["direction"] == "in"]

    sesion.operar("agregar_carril", "N", "in", "mixed")
    assert entrada() == [(0, "brt"), (1, "mixed"), (2, "mixed"), (3, "bici")]
    sesion.operar("quitar_carril", "N", "in", 0)
    sesion.operar("sentido_carril", "N", "in", 0)
    assert entrada() == [(0, "mixed"), (1, "bici")]


def test_exporta_conflictos_por_usuario(sesion):
    sesion.calcular()
    libro = openpyxl.load_workbook(io.BytesIO(sesion.exportar("xlsx", 0)))
    hoja = libro["Conflictos X y M"]
    texto = " ".join(str(c.value) for f in hoja.iter_rows() for c in f)
    for esperado in ("vehicle", "brt", "bici", "X: cruce (84). M: convergencia (12)"):
        assert esperado in texto
    assert sesion.exportar("pdf", 0)[:4] == b"%PDF"
