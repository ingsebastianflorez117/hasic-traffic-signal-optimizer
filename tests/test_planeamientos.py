"""Cebras por mitades, cicloruta, canal de la derecha, calzada lateral y glorietas de la versión 0.7.0."""

import copy
import json
from pathlib import Path

import numpy as np
import pytest

from hasic.core import esquema
from hasic.core.codificacion import codigo_peatonal
from hasic.core.conflictos import INCOMPATIBLE, PERMITIDO
from hasic.core.entretiempos import largos_de_tramos
from hasic.core.geometria import Geometria
from hasic.core.modelo import ErrorDeDatos
from hasic.core.motor import calcular
from hasic.web.sesion_compleja import SesionCompleja

DATOS = Path(__file__).parent.parent / "data/v2"


def documento(nombre):
    return json.loads((DATOS / f"{nombre}.json").read_text(encoding="utf-8"))


def acceso(doc, a):
    return next(x for x in doc["intersections"][0]["accesses"] if x["id"] == a)


def inter(doc):
    return esquema.a_interseccion(esquema.leer(json.dumps(doc)))


def resultado(doc):
    return calcular(inter(doc))


@pytest.fixture(scope="module")
def avenida():
    return resultado(documento("avenida_por_mitades"))


def nombres(r):
    return [g.nombre for g in r.grupos]


def relacion(r, a, b):
    n = nombres(r)
    return r.conflictos[n.index(a), n.index(b)]


def juntos(r, a, b):
    n = nombres(r)
    return any({n.index(a), n.index(b)} <= set(f.grupos) for f in r.optimo.plan.fases)


def test_codigos_de_la_figura_4_7():
    """Entradas 21 a 24 y salidas 31 a 34; 31 es la salida del Sur, hacia donde va el movimiento 1."""
    assert [codigo_peatonal(a) for a in "NSOE"] == ["21", "22", "23", "24"]
    assert [codigo_peatonal(a, "salida") for a in "SNEO"] == ["31", "32", "33", "34"]
    assert [codigo_peatonal(a, "canal") for a in "NSOE"] == ["291", "292", "293", "294"]


def test_cada_mitad_tiene_grupo_y_conflictos_propios(avenida):
    r = avenida
    assert {"21", "32", "22", "31", "23", "34", "24", "33"} <= set(nombres(r))
    # El directo 1 corta la entrada del Norte y la salida del Sur, y deja libres las otras dos mitades.
    assert relacion(r, "1-9(1)", "21") == relacion(r, "1-9(1)", "31") == INCOMPATIBLE
    assert relacion(r, "1-9(1)", "32") == relacion(r, "1-9(1)", "22") == 0


def test_por_mitades_el_verde_y_el_despeje_son_los_de_cada_mitad():
    doc = documento("avenida_por_mitades")
    juntas = copy.deepcopy(doc)
    acceso(juntas, "S")["crosswalk"]["split"] = False
    acceso(juntas, "S")["splitter_island"].update(enabled=False)
    a, b = resultado(doc), resultado(juntas)
    assert "31" not in nombres(b)
    t = lambda r: r.entretiempos[nombres(r).index("22"), nombres(r).index("2-9(2)")]
    assert t(a) < t(b)


def test_sin_separador_no_hay_mitades():
    doc = documento("avenida_por_mitades")
    acceso(doc, "N")["splitter_island"].update(enabled=False)
    geo = Geometria(inter(doc))
    assert len(largos_de_tramos(geo, "N")) == 1


def test_cicloruta_con_los_peatones_o_con_semaforo_propio(avenida):
    assert "43-44 (S)" in nombres(avenida) and not any("(E)" in n for n in nombres(avenida))
    assert relacion(avenida, "43-44 (S)", "2-9(2)") == INCOMPATIBLE
    doc = documento("avenida_por_mitades")
    acceso(doc, "S")["crosswalk"]["bike_crossing"]["own_signal"] = False
    assert "43-44 (S)" not in nombres(resultado(doc))


def test_bicicletas_en_su_carril_llevan_un_4_antepuesto(avenida):
    assert {"43", "44"} <= set(nombres(avenida))


def test_canal_de_la_derecha(avenida):
    isla = [x for x in avenida.geo.islas if x.seleccion == ["canal", "E"]]
    assert len(isla) == 1
    assert relacion(avenida, "9(4)", "294") == INCOMPATIBLE
    assert relacion(avenida, "4", "294") == 0
    assert relacion(avenida, "9(4)", "24") == 0  # la entrada se cruza sin pasar por el canal
    # La isla queda fuera del recorrido de su propio giro.
    assert not [h for h in avenida.geometria if "canal" in h.detalle and h.tema == "Isla sobre un carril"]
    assert not [h for h in avenida.geometria if h.tema == "Isla en la trayectoria" and "9(4)" in h.detalle]


def test_canal_que_cede_el_paso_se_calcula_por_brechas():
    doc = documento("avenida_por_mitades")
    acceso(doc, "E")["right_turn_channel"]["yield"] = True
    r = resultado(doc)
    [canal] = [c for c in r.carriles if c.cede]
    assert (canal.acceso, canal.brecha[0]) == ("E", pytest.approx(3600 / 3.3))
    i = nombres(r).index("9(4)")
    assert not r.grupos[i].semaforo
    assert r.optimo.demora < 200


def test_calzada_lateral_deja_un_separador_y_divide_la_cebra(avenida):
    geo = avenida.geo
    lateral = [x for x in geo.islas if x.seleccion == ["carril", "O", "in", 4]]
    assert len(lateral) == 1 and lateral[0].clase == "refuge"
    ancho = np.ptp(np.array(lateral[0].vertices) @ geo.accesos["O"].r)
    assert ancho == pytest.approx(4)
    (d0, w0), (d1, w1) = geo.accesos["O"].carriles[3:5]
    assert d1 - d0 == pytest.approx(4 + (w0 + w1) / 2)


@pytest.mark.parametrize("valor, esperada", [("permissive", PERMITIDO), ("protected", INCOMPATIBLE)])
def test_la_izquierda_se_decide_por_acceso(valor, esperada):
    doc = documento("avenida_por_mitades")
    acceso(doc, "N")["left_turn"] = valor
    r = resultado(doc)
    assert relacion(r, "5", "2-9(2)") == esperada
    if esperada == INCOMPATIBLE:
        assert not juntos(r, "5", "2-9(2)")


def test_glorieta_con_semaforos_en_las_cebras():
    r = resultado(documento("glorieta_cebras"))
    for a, entrada, salida in (("N", "21", "32"), ("S", "22", "31"), ("O", "23", "34"), ("E", "24", "33")):
        assert relacion(r, f"Salida {a}", salida) == INCOMPATIBLE
        assert relacion(r, f"Salida {a}", entrada) == 0
        assert not juntos(r, f"Salida {a}", salida)
    # Las entradas no se excluyen entre sí: en el anillo ceden el paso.
    assert relacion(r, "1-5-9(1)", "3-7-9(3)") != INCOMPATIBLE
    assert len(r.optimo.plan.fases) == 2 and not r.optimo.fallas


def test_avenida_que_atraviesa_la_glorieta():
    r = resultado(documento("glorieta_avenida"))
    directos = [t for t in r.geo.trayectorias if t.codigo in ("3", "4")]
    assert directos and all(t.arco is None for t in directos)
    assert all(t.arco for t in r.geo.trayectorias if t.codigo in ("1", "2", "7"))
    pasan = [float(np.linalg.norm(t.en(np.linspace(0, t.s[-1], 200)), axis=1).min()) for t in directos]
    assert max(pasan) < 12  # por dentro de la isla central, de 25 m de radio
    assert relacion(r, "3-7-9(3)", "1-5-9(1)") == INCOMPATIBLE


@pytest.mark.parametrize("nombre", ["avenida_por_mitades", "glorieta_cebras", "glorieta_avenida"])
def test_los_ejemplos_se_guardan_iguales_y_exportan(nombre):
    texto = (DATOS / f"{nombre}.json").read_text(encoding="utf-8")
    s = SesionCompleja(texto)
    antes = json.loads(s.documento())["intersections"][0]["accesses"]
    s.abrir(s.documento())
    assert json.loads(s.documento())["intersections"][0]["accesses"] == antes
    assert json.loads(s.calcular())["planes"]
    assert s.exportar("pdf", 0)[:4] == b"%PDF"
    assert s.exportar("xlsx", 0)[:2] == b"PK"


def test_deshacer_las_operaciones_nuevas():
    s = SesionCompleja((DATOS / "cruce_carriles_separados.json").read_text(encoding="utf-8"))
    for op in (("mitades", "E", True), ("cicloruta", "E", True), ("canal_derecha", "O", True), ("izquierda", "O", "protected")):
        antes = json.loads(s.documento())["intersections"]
        s.operar(*op)
        assert json.loads(s.documento())["intersections"] != antes, op
        s.historia(-1)
        assert json.loads(s.documento())["intersections"] == antes, op


@pytest.mark.parametrize("eje", [["N"], ["N", "E"], ["NE", "SO"]])
def test_la_avenida_exige_dos_accesos_opuestos(eje):
    doc = documento("glorieta_avenida")
    doc["intersections"][0]["roundabout"]["through_axis"] = eje
    with pytest.raises(ErrorDeDatos, match="through_axis"):
        esquema.leer(json.dumps(doc))
