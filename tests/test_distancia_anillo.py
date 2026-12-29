"""Fase 1C.1: la distancia al anillo mueve la cebra, la línea y los semáforos, y con ella el cálculo."""

import json
from pathlib import Path

import pytest

from hasic.web.sesion_compleja import SesionCompleja

DATOS = Path(__file__).parent / "datos"
ARCHIVOS = ("glorieta_1c1.json", "glorieta_1c1_senda.json")


def abrir(nombre=ARCHIVOS[0]):
    return SesionCompleja((DATOS / nombre).read_text(encoding="utf-8"))


def a_distancia(s, d):
    s.fijar(json.dumps([[["intersections", 0, "accesses", i, "crosswalk", "offset_m"], d] for i in range(4)]))
    return json.loads(s.calcular())


def temas(r, estado):
    filas = r["planes"][0]["hallazgos"]["filas"]
    return [(f[1], f[2]) for f in filas if f[0] == estado]


@pytest.mark.parametrize("archivo", ARCHIVOS)
def test_de_20_a_5_m_cambia_el_calculo(archivo):
    s = abrir(archivo)
    lejos, cerca = a_distancia(s, 20), a_distancia(s, 5)
    p, q = lejos["planes"][0], cerca["planes"][0]
    assert cerca["entretiempos"]["filas"] != lejos["entretiempos"]["filas"]
    assert (q["ciclo"], q["demora"], q["perdido"]) != (p["ciclo"], p["demora"], p["perdido"])
    # Los recorridos por el anillo son los mismos, así que sus puntos no cambian de número.
    assert [cerca[k] for k in ("cruces", "convergencias", "divergencias")] == [
        lejos[k] for k in ("cruces", "convergencias", "divergencias")]
    # Las fallas de geometría son las mismas; lo que aparece es operativo, una por acceso.
    assert temas(lejos, "No cumple") == temas(cerca, "No cumple")
    bloqueo = [t for t in temas(cerca, "Advertencia") if t[1] == "Bloqueo del anillo por cola"]
    assert len(bloqueo) == 4 and not [t for t in temas(lejos, "Advertencia") if "Bloqueo" in t[1]]
    otra = SesionCompleja(s.documento())
    assert json.loads(otra.calcular())["planes"] == cerca["planes"]


def test_distancias_de_un_archivo_sin_radios_del_invias():
    """La curva de la esquina ya no aleja la cebra: queda donde dice el JSON."""
    s = abrir()
    assert s._cruce["accesses"][0]["entry_radius_m"] is None
    for d in (1, 3, 5, 8, 20):
        a_distancia(s, d)
        for x in json.loads(s.estado())["distancias"].values():
            assert x == {"cebra": d, "linea": pytest.approx(d + 3.2), "semaforos": pytest.approx(d + 3.2)}


def test_arrastrar_mueve_el_conjunto():
    for tipo, acercar in (("linea", 15), ("semaforo", 15), ("retranqueo", 15)):
        s = abrir()
        s.seleccionar("cebra", "E")
        c = next(c for c in json.loads(s.estado())["controles"]
                 if c["tipo"] == tipo and (tipo == "retranqueo" or f" {'parada E' if tipo == 'linea' else 'E-1'}" in c["ayuda"]))
        s.mover(tipo, c["indice"], c["x"] - acercar, c["y"])
        este = s._datos("E")
        assert (este["crosswalk"]["offset_m"], este["stop_line"]["offset_m"]) == (5, 1.2), tipo


def test_igualar_en_todos_los_accesos():
    s = abrir()
    s.fijar(json.dumps([[["intersections", 0, "accesses", 2, "crosswalk", "offset_m"], 5]]))
    s.operar("igualar_distancia", "O")
    assert {x["crosswalk"]["offset_m"] for x in s._cruce["accesses"]} == {5}


@pytest.mark.parametrize("factor, limite", [(0, 60), (3, 200)])
def test_el_ciclo_de_la_glorieta_queda_entre_60_y_200(factor, limite):
    s = abrir()
    for x in s._cruce["accesses"]:
        x["crosswalk"]["pedestrians_per_hour"] *= factor
        for v in x["volumes"]["vehicle"].values():
            v.update({k: n * factor for k, n in v.items() if k != "phf"})
    for d in (20, 5):
        ciclos = [p["ciclo"] for p in a_distancia(s, d)["planes"]]
        assert all(60 <= c <= 200 for c in ciclos)
        assert factor == 0 or ciclos[0] == limite
