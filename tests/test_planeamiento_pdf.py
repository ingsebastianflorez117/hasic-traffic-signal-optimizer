"""Planeamiento en PDF con las hojas que usa Bogotá (0.10.0)."""

from pathlib import Path

import pytest

from hasic.core import esquema
from hasic.core.modelo import ErrorDeDatos
from hasic.core.motor import calcular
from hasic.utils import planeamiento as pl
from hasic.utils.vissim import grupos_nuevos, leer_sig, sig_nuevo
from hasic.web.sesion_compleja import SesionCompleja

DATOS = Path(__file__).parent.parent / "data/v2"


def resultado(nombre):
    return calcular(esquema.a_interseccion(esquema.leer((DATOS / f"{nombre}.json").read_text(encoding="utf-8"))))


@pytest.mark.parametrize("nombre", ["cruce_brt_bici", "glorieta_semaforizada", "glorieta_cebras", "avenida_por_mitades"])
def test_seis_hojas_con_todos_los_grupos(nombre, tmp_path, monkeypatch):
    res, escrito = resultado(nombre), []
    original = pl._texto
    monkeypatch.setattr(pl, "_texto", lambda c, x, y, s, *a, **k: (escrito.append(str(s)), original(c, x, y, s, *a, **k)))
    ruta = tmp_path / "p.pdf"
    pl.exportar_planeamiento(res, ruta)
    assert ruta.read_bytes().count(b"/Type /Page\n") == 6
    for g in grupos_nuevos(res):  # ficha, dos matrices por fila y columna, y programa
        assert escrito.count(g.nombre) >= 6, g.nombre
    assert escrito.count(pl.AVISO) == 6


def test_tiempos_iguales_a_los_del_sig():
    """El rojo del .sig empieza cuando termina el amarillo, o el verde si es peatonal, del planeamiento."""
    res = resultado("avenida_por_mitades")
    sc = leer_sig(sig_nuevo(res, [("A", res.optimo)]))
    ordenes = {s.get("sg_id"): {c.get("display"): int(c.get("begin")) // 1000 for c in s.iter("cmd")} for s in sc.find("progs").iter("sg")}
    ciclo = round(res.optimo.plan.ciclo)
    for g in grupos_nuevos(res):
        ini, fin, dur, reserva = pl._tiempos_grupo(res, res.optimo.plan, g)
        assert reserva >= 0
        if dur < ciclo:
            cola = 0 if res.grupos[g.propio].peatonal else pl.fijos(res, g.propio)[0]
            assert ordenes[g.id] == {"3": ini, "1": (fin + cola) % ciclo}, g.nombre


def test_barras_que_pasan_por_el_final_del_ciclo():
    assert pl._barras(60, 50, 20) == [(50, 60), (0, 10)]
    assert pl._barras(60, -2, 2) == [(58, 60)]


@pytest.mark.parametrize(("nombre", "partes"), [
    ("3290 KR 81A x CL 59 S", ("3290", "KR 81A x CL 59 S")), ("3282-a - CL 59B S", ("3282-a", "CL 59B S")),
    ("Cruce tipo", ("", "Cruce tipo")), ("3290", ("3290", "3290"))])
def test_numero_externo(nombre, partes):
    assert pl.partes_del_nombre(nombre) == partes


def test_sesion_y_glorieta_sin_semaforos():
    s = SesionCompleja((DATOS / "cruce_brt_bici.json").read_text(encoding="utf-8"))
    s.calcular()
    assert s.exportar("planeamiento", 0)[:4] == b"%PDF"
    s.nueva("miniglorieta")
    s.calcular()
    with pytest.raises(ErrorDeDatos, match="semáforos"):
        s.exportar("planeamiento", 0)
