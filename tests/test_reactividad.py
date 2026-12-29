"""Fase 1B.1: lo que se elimina o se mueve en el dibujo cambia el cálculo, sin restos de lo anterior."""

import json
from pathlib import Path

import pytest

from hasic.core import esquema
from hasic.core.geometria import Geometria
from hasic.core.motor import calcular
from hasic.utils import graficos, tablas
from hasic.utils.planta import cabezas, extremos_cebra
from hasic.web.sesion_compleja import SesionCompleja

GLORIETA = (Path(__file__).parent.parent / "data/v2/glorieta_semaforizada.json").read_text(encoding="utf-8")


@pytest.fixture
def sesion():
    return SesionCompleja(GLORIETA)


def indice_brt(s, a, sentido):
    return next(i for i, c in enumerate(s._carriles(a, sentido)) if c["type"] == "brt")


def eliminar(s, nombre, *args, opcion=None):
    filas = json.loads(s.impacto(nombre, *args))
    decisiones = [[f["acceso"], f["usuario"], f["movimiento"], opcion or f["elegida"]] for f in filas if f["elegida"]]
    s.operar_con(json.dumps(decisiones), nombre, *args)
    return filas


def geometria(s):
    return Geometria(s.inter)


def test_eliminar_el_carril_brt_quita_su_demanda(sesion):
    antes = json.loads(sesion.calcular())
    filas = eliminar(sesion, "quitar_carril", "N", "in", indice_brt(sesion, "N", "in"))
    assert [(f["usuario"], f["volumen"], f["elegida"]) for f in filas] == [("brt", 12, "eliminar")]
    eliminar(sesion, "quitar_carril", "S", "out", indice_brt(sesion, "S", "out"))
    ahora = json.loads(sesion.calcular())
    assert antes["brt"] == 12 and ahora["brt"] == 0
    assert "BRT" not in json.dumps([ahora["planes"][0]["hallazgos"], ahora["entretiempos"], ahora["demanda"]])
    for k in ("cruces", "convergencias", "divergencias"):
        assert ahora[k] < antes[k]
    assert ahora["planes"][0]["ciclo"] < antes["planes"][0]["ciclo"]
    assert ahora["firma"] != antes["firma"]
    assert ahora["firma"] == json.loads(sesion.estado())["firma"]


def test_impacto_no_cambia_el_documento(sesion):
    doc = sesion.documento()
    sesion.impacto("quitar_acceso", "O")
    assert sesion.documento() == doc


def test_conservar_el_brt_por_mixto_mantiene_la_demanda(sesion):
    eliminar(sesion, "quitar_carril", "N", "in", indice_brt(sesion, "N", "in"), opcion="mantener")
    assert json.loads(sesion.calcular())["brt"] == 12


def test_quitar_un_movimiento_no_ofrece_el_mismo_carril(sesion):
    i = next(i for i, c in enumerate(sesion._carriles("N", "in")) if "9(1)" in c["movements"])
    fila = next(f for f in json.loads(sesion.impacto("movimiento", "N", i, "9(1)")) if f["movimiento"] == "9(1)")
    assert fila["elegida"] == "eliminar"
    assert f"carril:{i}" not in [v for v, _ in fila["opciones"]]


def test_deshacer_vuelve_al_mismo_calculo(sesion):
    antes = sesion.calcular()
    eliminar(sesion, "quitar_carril", "N", "in", indice_brt(sesion, "N", "in"))
    sesion.historia(-1)
    assert sesion.calcular() == antes


def test_eliminar_un_acceso_no_deja_restos(sesion):
    eliminar(sesion, "quitar_acceso", "O")
    estado = json.loads(sesion.estado())
    assert estado["huerfanos"] == []
    ids = {x["id"] for x in sesion._cruce["accesses"]}
    assert ids == {"N", "S", "E"}
    for x in sesion._cruce["accesses"]:  # cada volumen que queda tiene un carril que lo atiende
        con_volumen = {m for m, v in x["volumes"]["vehicle"].items() if sum(v.values()) > v.get("phf", 0)}
        assert con_volumen <= {m for c in x["lanes"] for m in c["movements"]}
    assert "Oeste" not in json.dumps(json.loads(sesion.calcular())["planes"][0]["hallazgos"])


def test_avisa_el_volumen_sin_carril(sesion):
    for c in sesion._carriles("E", "in"):
        if "8" in c["movements"]:
            c["movements"].remove("8")
    huerfanos = json.loads(sesion.estado())["huerfanos"]
    assert [h[:3] for h in huerfanos] == [["E", "vehicle", "8"]]


def test_mover_el_semaforo_mueve_la_linea_y_cambia_los_entretiempos(sesion):
    antes = json.loads(sesion.calcular())["entretiempos"]["filas"]
    c = next(c for c in json.loads(sesion.estado())["controles"] if c["ayuda"].startswith("Semáforo E-1"))
    sesion.mover("semaforo", c["indice"], c["x"] + 8, c["y"])
    doc = json.loads(sesion.documento())
    este = next(x for x in doc["intersections"][0]["accesses"] if x["id"] == "E")
    # En una glorieta, la cebra va con la línea: cambia la distancia al anillo y no la que hay entre ellas.
    assert (este["crosswalk"]["offset_m"], este["stop_line"]["offset_m"]) == (28, 1.2)
    assert json.loads(sesion.calcular())["entretiempos"]["filas"] != antes


def test_cabezas_por_acceso(sesion):
    geo = geometria(sesion)
    assert {a: len(cabezas(geo, a)) for a in geo.accesos} == {"N": 3, "S": 2, "O": 2, "E": 2}
    for a, g in geo.accesos.items():
        for c in cabezas(geo, a):
            t = float((c.punto - g.punto(0, 0)) @ (g.punto(1, 0) - g.punto(0, 0)))
            assert g.cebra_fin < t < g.cebra_fin + 2  # justo antes de la cebra


def test_el_rotulo_de_la_cebra_suma_los_tramos_reales(sesion):
    geo = geometria(sesion)
    g, acc = geo.accesos["N"], geo.inter.accesos["N"]
    assert graficos.rotulo_cebra(geo, "N").startswith("2.0 × (6.6 + 10.1)")
    a, b = extremos_cebra(g, acc.cebra)
    assert abs(b - a) == pytest.approx(6.6 + 10.1 + acc.separador)
    assert sum(c.ancho for c in acc.carriles) == pytest.approx(10.1)
    assert sum(c.ancho for c in acc.salidas) == pytest.approx(6.6)


def test_el_desglose_explica_la_demora():
    res = calcular(esquema.a_interseccion(esquema.normalizar(json.loads(GLORIETA))))
    ev = res.planes[0]
    for r in ev.desempeno:
        if r.carril.flujo:
            assert r.demora == pytest.approx(r.d1 + r.d2)
    q = sum(r.carril.flujo for r in ev.desempeno)
    assert sum(r.demora * r.carril.flujo for r in ev.desempeno) / q == pytest.approx(ev.demora)
    for tabla in (tablas.desglose_demora(res, ev), tablas.demora_por_fase(res, ev), tablas.demora_por_movimiento(res, ev)):
        assert sum(float(v) for v in tabla["Aporte (%)"]) == pytest.approx(100, abs=0.6)


def test_glorieta_basica_desde_cero():
    s = SesionCompleja()
    s.nueva("glorieta_basica")
    geo = geometria(s)
    assert len(geo.accesos) == 4 and len(geo.inter.glorieta.carriles) == 2
    for acc in geo.inter.accesos.values():
        assert (len(acc.carriles), len(acc.salidas)) == (1, 1)
        assert acc.cebra is not None and acc.separador > 0
    r = json.loads(s.calcular())
    assert (r["cruces"], r["convergencias"], r["divergencias"]) == (8, 24, 24)
