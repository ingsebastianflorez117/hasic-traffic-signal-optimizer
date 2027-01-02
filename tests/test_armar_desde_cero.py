"""Lo que hizo falta para armar con el editor, desde cero, los cruces de los planeamientos (0.10.1)."""

import json

import pytest

from hasic.core import esquema
from hasic.core.motor import calcular
from hasic.web.sesion_compleja import SesionCompleja


def accesos(s):
    return {a["id"]: a for a in json.loads(s.documento())["intersections"][0]["accesses"]}


def test_pasar_la_salida_a_bici_no_borra_el_carril_bici_de_enfrente():
    s = SesionCompleja()
    s.operar("agregar_carril", "O", "in", "bici")
    s.operar("agregar_carril", "E", "out", "mixed")
    assert json.loads(s.impacto("tipo_carril", "E", "out", 1, "bici")) == []
    s.operar("tipo_carril", "E", "out", 1, "bici")
    # Al contrario sí se pierde algo: la bicicleta se queda sin su salida propia.
    filas = json.loads(s.impacto("tipo_carril", "E", "out", 1, "mixed"))
    assert [(f["acceso"], f["usuario"], f["movimiento"]) for f in filas] == [("O", "bici", "3")]


@pytest.mark.parametrize("grados", [35, -110])
def test_girar_toda_la_interseccion_no_cambia_el_calculo(grados):
    s = SesionCompleja()
    s.operar("agregar_isla", None, None, "island")
    s.operar("isla_acceso", 0, None)
    antes, r0 = accesos(s), calcular(esquema.a_interseccion(json.loads(s.documento())))
    s.operar("girar_todo", grados)
    for a, x in accesos(s).items():
        assert x["angle_deg"] == pytest.approx((antes[a]["angle_deg"] + grados) % 360)
    r1 = calcular(esquema.a_interseccion(json.loads(s.documento())))
    assert len(r0.puntos) == len(r1.puntos)
    assert r0.optimo.plan.ciclo == r1.optimo.plan.ciclo
    assert r0.entretiempos == pytest.approx(r1.entretiempos, nan_ok=True)
    assert [(h.estado, h.tema) for h in r0.geometria] == [(h.estado, h.tema) for h in r1.geometria]
