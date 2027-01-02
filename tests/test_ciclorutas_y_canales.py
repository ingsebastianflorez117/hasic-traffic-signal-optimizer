"""Ciclorutas por el separador y junto al andén, canal de la derecha con su cruce y desplazamiento (0.8.0)."""

import json
from pathlib import Path

import numpy as np
import pytest

from hasic.core import esquema
from hasic.core.geometria import Geometria, pisa
from hasic.core.motor import calcular
from hasic.utils import planta
from hasic.web.sesion_compleja import SesionCompleja

DATOS = Path(__file__).parent.parent / "data/v2"


def documento(nombre="avenida_cicloruta_central"):
    return json.loads((DATOS / f"{nombre}.json").read_text(encoding="utf-8"))


def acceso(doc, a):
    return next(x for x in doc["intersections"][0]["accesses"] if x["id"] == a)


def inter(doc):
    return esquema.a_interseccion(esquema.leer(json.dumps(doc)))


def nombres(r):
    return [g.nombre for g in r.grupos]


@pytest.fixture(scope="module")
def avenida():
    return calcular(inter(documento()))


def test_los_dos_sentidos_de_la_cicloruta_central_van_juntos(avenida):
    g = avenida.geo.accesos["E"]
    assert g.ciclo_central
    (d0, w0), (d1, w1) = g.carriles[0], g.salidas[0]
    assert d0 - w0 / 2 == pytest.approx(d1 + w1 / 2)  # sin separador entre ellos
    assert g.mediana[1] - g.mediana[0] == pytest.approx(2 * 1.3 + 2 * 1.2)
    assert {"43", "44"} <= set(nombres(avenida))


def test_la_plataforma_de_la_cicloruta_parte_la_cebra(avenida):
    """El peatón espera junto a la cicloruta: cada mitad cruza solo su calzada."""
    assert {"24", "33", "23", "34"} <= set(nombres(avenida))
    assert len(avenida.geo.accesos["E"].partes) == 3  # entrada, salida y canal
    assert not avenida.optimo.fallas


def test_una_cicloruta_que_termina_es_solo_geometria():
    doc = documento()
    acceso(doc, "O")["lanes"] = [c for c in acceso(doc, "O")["lanes"] if c["type"] != "bici"]
    acceso(doc, "O")["volumes"]["bici"] = {}
    acceso(doc, "E")["volumes"]["bici"] = {}
    next(c for c in acceso(doc, "E")["lanes"] if c["type"] == "bici")["movements"] = []
    r = calcular(inter(doc))
    assert r.geo.accesos["E"].ciclo_central and not {"43", "44"} & set(nombres(r))


def test_los_dos_carriles_de_derecha_van_por_el_canal(avenida):
    geo = avenida.geo
    derechas = [t for t in geo.trayectorias if t.acceso == "E" and t.por_canal]
    assert sorted(t.carril for t in derechas) == [3, 4]
    isla = next(x for x in geo.islas if x.seleccion == ["canal", "E"])
    assert not any(pisa(t, isla.vertices, 2.2) for t in geo.trayectorias)
    assert "294" in nombres(avenida)


def test_el_cruce_del_canal_es_perpendicular_y_se_puede_correr_o_quitar(avenida):
    via = avenida.geo.accesos["E"].via_canal
    p, q = via.cruce(False) if via.s_ciclo is None else via.cruce(True)
    eje = (np.array(q) - p) / np.linalg.norm(np.array(q) - p)
    radial = (np.array(p) - via.centro) / np.linalg.norm(np.array(p) - via.centro)
    assert abs(float(eje @ radial)) == pytest.approx(1, abs=0.01)
    doc = documento()
    acceso(doc, "E")["right_turn_channel"]["crossing"] = 0.8
    assert Geometria(inter(doc)).accesos["E"].via_canal.s_cruce != pytest.approx(via.s_cruce)
    acceso(doc, "E")["right_turn_channel"]["crosswalk"] = False
    assert "294" not in nombres(calcular(inter(doc)))


def test_la_cicloruta_junto_al_anden_no_cambia_el_calculo(avenida):
    doc = documento()
    acceso(doc, "N")["side_paths"] = [{"side": "in"}, {"side": "out"}]
    r = calcular(inter(doc))
    assert len(r.geo.ciclorutas()) > len(avenida.geo.ciclorutas())
    assert nombres(r) == nombres(avenida)
    np.testing.assert_array_equal(r.entretiempos, avenida.entretiempos)
    assert r.optimo.demora == avenida.optimo.demora


def test_solo_cabe_una_cicloruta_por_lado():
    doc = documento()
    acceso(doc, "N")["side_paths"] = [{"side": "in"}, {"side": "in"}]
    with pytest.raises(esquema.ErrorDeDatos, match="side_paths"):
        inter(doc)


def test_el_desplazamiento_corre_todo_el_acceso(avenida):
    doc = documento()
    acceso(doc, "N")["lateral_shift_m"] = 3
    g, h = avenida.geo.accesos["N"], Geometria(inter(doc)).accesos["N"]
    assert h.carriles[0][0] - g.carriles[0][0] == pytest.approx(3)
    assert h.salidas[0][0] - g.salidas[0][0] == pytest.approx(3)


def test_la_cabeza_del_canal_no_se_mueve_con_las_demas(avenida):
    cabezas = planta.cabezas(avenida.geo, "E")
    assert [c.movible for c in cabezas].count(False) == 1 and not cabezas[-1].movible


def test_editor_pone_y_quita_la_cicloruta_central():
    s = SesionCompleja()
    s.operar("cicloruta_central", "N", True)
    assert s._carriles("N", "in")[0]["type"] == "bici" and not s._carriles("N", "in")[0]["movements"]
    s.operar("cicloruta_central", "S", True)
    assert [s._carriles(a, "in")[0]["movements"] for a in "NS"] == [["1"], ["2"]]
    s.operar("cicloruta_central", "S", False)
    assert s._carriles("S", "in")[0]["type"] == "mixed" and not s._carriles("N", "in")[0]["movements"]
    separador = s._datos("S")["splitter_island"]
    assert separador["enabled"] and separador["width_m"] == pytest.approx(4.6)
