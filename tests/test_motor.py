"""Propiedades del cálculo completo, sobre muchas intersecciones distintas."""

import copy
import itertools
import math
import random
from pathlib import Path

import numpy as np
import pytest

from hasic.core.codificacion import GIROS, codigo_peatonal, destino
from hasic.core.conflictos import INCOMPATIBLE, PERMITIDO
from hasic.core.fases import verificar
from hasic.core.modelo import (
    Carril,
    ErrorDeDatos,
    FaseManual,
    Interseccion,
    Volumen,
    interseccion_nueva,
)
from hasic.core.motor import calcular
from hasic.core.normativa import Normativa, ancho_minimo_cebra, ubicacion_sp23

codigos_a_acceso = {"21": "N", "22": "S", "23": "O", "24": "E"}
EJEMPLOS = sorted((Path(__file__).parent.parent / "data").glob("*.json"))

DATOS = Path(__file__).parent.parent / "data"


def con_volumen(factor=1.0):
    inter = interseccion_nueva()
    for a, vols in zip("NSOE", [(80, 400, 60), (90, 450, 50), (70, 300, 80), (60, 320, 50)]):
        inter.accesos[a].volumenes = {
            g: Volumen(livianos=v * factor) for g, v in zip(GIROS, vols)
        }
    return inter


def conflicto(res, a, b):
    i, j = (next(k for k, g in enumerate(res.grupos) if c in g.codigos) for c in (a, b))
    return res.conflictos[i, j]


def test_matriz_de_un_cruce_estandar():
    res = calcular(con_volumen())
    assert (res.conflictos == res.conflictos.T).all()
    for a, b in [("1", "3"), ("1", "4"), ("2", "3"), ("1", "6"), ("2", "5"), ("3", "8"),
                 ("4", "7"), ("5", "3"), ("6", "4"), ("7", "2"), ("8", "1"), ("5", "7")]:
        assert conflicto(res, a, b) == INCOMPATIBLE, (a, b)
    for a, b in [("1", "2"), ("3", "4"), ("1", "5"), ("5", "6"), ("7", "8")]:
        assert conflicto(res, a, b) == 0, (a, b)
    assert conflicto(res, "9(1)", "23") == PERMITIDO
    assert conflicto(res, "5", "24") == INCOMPATIBLE  # izquierda con flecha propia


def test_todo_vehiculo_choca_con_la_cebra_de_su_acceso():
    for ruta in EJEMPLOS:
        res = calcular(Interseccion.abrir(ruta))
        for t in res.geo.trayectorias:
            for a in {t.acceso, t.salida}:
                cruza = [p for p in res.puntos if p.a == t.codigo and p.b == codigo_peatonal(a)]
                assert cruza, (t.codigo, a)
            assert conflicto(res, t.codigo, codigo_peatonal(t.acceso)) == INCOMPATIBLE


def test_simetria_de_la_geometria():
    """Al girar 180° un cruce simétrico, los entretiempos no cambian."""
    res = calcular(con_volumen())
    n = {g.nombre: i for i, g in enumerate(res.grupos)}
    e = res.entretiempos
    assert e[n["1-9(1)"], n["3-9(3)"]] == e[n["2-9(2)"], n["4-9(4)"]]
    assert e[n["5"], n["7"]] == e[n["6"], n["8"]]


def test_entretiempo_a_mano():
    """1 despeja y 3 entra: So y Se salen de las secciones transversales."""
    res = calcular(con_volumen())
    det = [d for d in res.detalles if (d.despeja, d.entra) == ("1", "3") and d.tipo == "cruce"]
    # Media calzada = 1 + 2·3.25 = 7.5; línea de detención = 7.5 + 2 + 4 + 1.2 = 14.7
    # Ambos usan el carril exterior de entrada, a 1 + 3.25·1.5 = 5.875 del eje.
    assert len(det) == 1
    assert det[0].s0 == pytest.approx(14.7 + 5.875, abs=0.01)
    assert det[0].se == pytest.approx(14.7 - 5.875, abs=0.01)
    esperado = 3 + (det[0].s0 + 6) / 10 - det[0].se / 7
    assert det[0].tz == pytest.approx(esperado)


def test_entretiempo_de_bicicletas():
    """Manual 4.4.4: la bicicleta despeja a 4 m/s con 1 s de paso y se calcula aparte."""
    inter = con_volumen()
    inter.accesos["N"].volumenes["directo"].bicicletas = 10
    det = [d for d in calcular(inter).detalles
           if (d.despeja, d.entra, d.usuario) == ("1", "3", "bicicleta")]
    assert len(det) == 1
    assert det[0].tz == pytest.approx(1 + det[0].s0 / 4 - det[0].se / 7)
    inter.parametros.despeje_bicicletas = False
    assert all(d.usuario != "bicicleta" for d in calcular(inter).detalles)


def test_entretiempo_con_peatones():
    """Manual 4.4.4: el peatón cruza toda la calzada con 1 s de paso; al entrar, De = 0."""
    res = calcular(con_volumen())
    for d in res.detalles:
        if d.usuario == "peatón":
            acceso = codigos_a_acceso[d.despeja]
            assert d.s0 == pytest.approx(res.geo.accesos[acceso].longitud_cebra)
            assert d.tz == pytest.approx(max(0, 1 + d.s0 / 1.2 - d.se / 7))
        elif d.tipo == "peatonal":
            assert d.te == 0


def test_plan_en_fase_unica_no_mezcla_incompatibles():
    res = calcular(con_volumen())
    for ev in res.planes:
        for f in ev.plan.fases:
            for i, j in itertools.combinations(f.grupos, 2):
                assert res.conflictos[i, j] != INCOMPATIBLE


def _aleatoria(rng):
    inter = interseccion_nueva()
    if rng.random() < 0.3:
        del inter.accesos[rng.choice("NSOE")]
    par = inter.parametros
    par.izquierda_permisiva = rng.random() < 0.4
    par.fase_peatonal_exclusiva = rng.random() < 0.25
    par.giro_con_peatones = rng.random() < 0.7
    par.metodo_ciclo = rng.choice(["webster", "rilsa"])
    par.metodo_amarillo = rng.choice(["rilsa", "cinematico"])
    par.perdida_arranque = rng.choice([2.0, 3.0])
    for a, acc in inter.accesos.items():
        acc.rumbo += rng.uniform(-15, 15)
        acc.separador = rng.choice([0, 2, 4])
        acc.radio_esquina = rng.uniform(3, 12)
        acc.velocidad = rng.choice([30, 40, 50, 60])
        acc.pendiente = rng.uniform(-4, 4)
        acc.cebra.existe = rng.random() < 0.85
        acc.cebra.ancho = rng.uniform(2, 6)
        acc.cebra.refugio = acc.separador > 0 and rng.random() < 0.5
        validos = [g for g in ("izquierda", "directo", "derecha") if destino(a, g) in inter.accesos]
        acc.carriles = [Carril(rng.uniform(2.8, 3.6), [g]) for g in validos]
        if rng.random() < 0.5 and len(acc.carriles) > 1:
            ultimo = acc.carriles.pop()
            acc.carriles[-1].giros += ultimo.giros
        acc.volumenes = {g: Volumen(livianos=rng.uniform(0, 350), motos=rng.uniform(0, 200),
                                    bicicletas=rng.choice([0, 20]), fhp=rng.uniform(0.8, 1)) for g in validos}
    return inter


@pytest.mark.parametrize("semilla", range(60))
def test_planes_seguros_en_intersecciones_al_azar(semilla):
    """El plan se verifica de nuevo, segundo a segundo, sin usar el código que lo creó."""
    res = calcular(_aleatoria(random.Random(semilla)))
    assert res.planes
    for ev in res.planes[:2]:
        plan, c = ev.plan, int(ev.plan.ciclo)
        assert ev.fallas == []
        assert sum(f.verde + f.entretiempo for f in plan.fases) == pytest.approx(plan.ciclo)
        assert set(plan.ventanas) == set(range(len(res.grupos)))
        verde = np.zeros((len(res.grupos), c), dtype=bool)
        for g, (ini, dur) in plan.ventanas.items():
            assert ini == int(ini) and dur == int(dur)
            assert dur >= res.datos.verde_min[g]
            verde[g, [(int(ini) + s) % c for s in range(int(dur))]] = True
        for g, h in itertools.permutations(range(len(res.grupos)), 2):
            if res.conflictos[g, h] == 0:
                continue
            juntos = (verde[g] & verde[h]).any()
            if res.conflictos[g, h] == INCOMPATIBLE:
                assert not juntos
            if juntos or math.isnan(res.entretiempos[g, h]):
                continue
            ini, dur = plan.ventanas[g]
            espera = next(s for s in range(c) if verde[h, int(ini + dur + s) % c])
            assert espera >= res.entretiempos[g, h]


def test_mas_demanda_no_reduce_el_ciclo():
    ciclos = [calcular(con_volumen(f)).optimo.plan.ciclo_requerido for f in (0.5, 0.8, 1.1)]
    assert ciclos == sorted(ciclos)


def test_el_ciclo_varia_con_la_demanda_entre_60_y_200():
    ciclos = [calcular(con_volumen(f)).optimo.plan.ciclo for f in (0.1, 0.8, 1.1, 3)]
    assert ciclos[0] == 60 and ciclos[-1] == 200
    assert 60 < ciclos[1] < ciclos[2] < 200


def test_sobresaturacion_se_informa():
    res = calcular(con_volumen(3))
    assert res.optimo.nivel == "F"
    assert any("supera la capacidad" in p for p in res.optimo.plan.problemas)


def test_ciclo_fijo():
    inter = con_volumen()
    inter.parametros.metodo_ciclo, inter.parametros.ciclo_fijo = "fijo", 100
    assert calcular(inter).optimo.plan.ciclo == 100


def test_fase_peatonal_exclusiva():
    inter = con_volumen()
    inter.parametros.fase_peatonal_exclusiva = True
    res = calcular(inter)
    peatones = {i for i, g in enumerate(res.grupos) if g.peatonal}
    con_peatones = [set(f.grupos) for f in res.optimo.plan.fases if peatones & set(f.grupos)]
    assert con_peatones == [peatones]


def test_plan_existente_inseguro():
    inter = con_volumen()
    inter.plan_existente = [
        FaseManual(["1", "9(1)", "2", "9(2)", "3", "9(3)"], 30, 3, 0),
        FaseManual(["4", "9(4)", "5", "6", "7", "8"], 30, 3, 0),
    ]
    res = calcular(inter)
    assert any("están en conflicto" in f for f in res.existente.fallas)
    assert any("entretiempo mínimo" in f for f in res.existente.fallas)
    assert any("no recibe verde" in p for p in res.existente.plan.problemas)


def test_plan_existente_igual_al_calculado_pasa():
    """El plan óptimo, copiado a mano como plan existente, no debe tener fallas."""
    inter = con_volumen()
    res = calcular(inter)
    inter.plan_existente = [
        FaseManual([c for g in f.grupos for c in res.grupos[g].codigos],
                   f.verde, f.amarillo, f.todo_rojo)
        for f in res.optimo.plan.fases
    ]
    otra = calcular(inter)
    assert otra.existente.fallas == []
    assert otra.existente.demora == pytest.approx(res.optimo.demora)
    assert verificar(otra.datos, otra.existente.plan) == []


@pytest.mark.parametrize("ruta", EJEMPLOS, ids=lambda r: r.stem)
def test_json_ida_y_vuelta(ruta, tmp_path):
    inter = Interseccion.abrir(ruta)
    inter.guardar(tmp_path / "x.json")
    assert Interseccion.abrir(tmp_path / "x.json") == inter


def test_errores_de_datos(tmp_path):
    inter = con_volumen()
    malo = copy.deepcopy(inter)
    malo.accesos["N"].volumenes["giro_u"] = Volumen(livianos=10)
    with pytest.raises(ErrorDeDatos, match=r"10\(1\)"):
        calcular(malo)
    malo = copy.deepcopy(inter)
    del malo.accesos["S"]
    with pytest.raises(ErrorDeDatos, match="no hay carril de salida por S"):
        calcular(malo)
    malo = copy.deepcopy(inter)
    malo.accesos["N"].volumenes["directo"].fhp = 0
    with pytest.raises(ErrorDeDatos, match="FHP"):
        calcular(malo)
    for texto in ("{", "[]", '{"accesos": 3}', '{"otro": 1}'):
        (tmp_path / "m.json").write_text(texto)
        with pytest.raises(ErrorDeDatos):
            Interseccion.abrir(tmp_path / "m.json")


def test_diagnostico_detecta_incumplimientos():
    inter = con_volumen()
    inter.accesos["N"].distancia_detencion = 0.8
    inter.accesos["S"].caras_semaforo = 1
    inter.accesos["E"].cebra.ancho = 1.5
    malos = {(h.lugar, h.tema) for h in calcular(inter).geometria
             if h.estado == "No cumple" and h.lugar != "Parámetros"}
    assert malos == {
        ("Acceso Norte", "Distancia línea de detención a cebra"),
        ("Acceso Sur", "Caras de semáforo"),
        ("Acceso Este", "Ancho de cebra"),
    }


def _hallazgos(inter, tema):
    res = calcular(inter)
    return [h for h in res.geometria + res.optimo.hallazgos if h.tema == tema]


def test_umbrales_que_dependen_de_los_datos():
    norma = Normativa()
    assert [ancho_minimo_cebra(norma, q) for q in (0, 500, 501, 750, 751, 1500, 9000)] == [
        2, 2, 2.5, 2.5, 3, 4, 10]
    assert [ubicacion_sp23(norma, v) for v in (30, 50, 60, 80, 120)] == [30, 30, 35, 75, 170]
    inter = con_volumen()
    inter.accesos["N"].carriles.insert(1, Carril(3.25, ["directo"]))
    inter.accesos["S"].velocidad = 60
    inter.accesos["S"].ancho_linea_detencion = 0.4
    inter.accesos["E"].cebra.retranqueo = 12
    malos = {(h.lugar, h.tema) for h in calcular(inter).geometria
             if h.estado == "No cumple" and h.lugar != "Parámetros"}
    assert malos == {
        ("Acceso Norte", "Caras de semáforo"), ("Acceso Sur", "Línea de detención"),
        ("Acceso Este", "Línea de detención a borde de la vía que cruza"),
    }


def test_no_bloquear_exige_demarcacion_y_senal():
    inter = con_volumen()
    assert _hallazgos(inter, "No bloquear intersección") == []
    inter.demarcacion_no_bloquear = True
    assert _hallazgos(inter, "No bloquear intersección")[0].estado == "No cumple"
    inter.senal_sr47 = True
    assert _hallazgos(inter, "No bloquear intersección")[0].estado == "Cumple"


def test_izquierda_permisiva_incumple_el_manual():
    inter = con_volumen()
    assert _hallazgos(inter, "Izquierda sin flecha propia") == []
    inter.parametros.izquierda_permisiva = True
    assert _hallazgos(inter, "Izquierda sin flecha propia")[0].estado == "No cumple"


def test_parametros_menos_exigentes_que_el_manual():
    inter = con_volumen()
    malos = [h.tema for h in calcular(inter).geometria if h.lugar == "Parámetros"]
    assert malos == ["Velocidad de despeje, giros cerrados"]  # 7 m/s, decisión del proyecto
    inter.parametros.v_despeje_giro_cerrado = 5
    assert not [h for h in calcular(inter).geometria if h.lugar == "Parámetros"]
    inter.parametros.verde_minimo_peatonal = 5
    inter.parametros.v_entrada_vehiculo = 40  # más exigente: no se reporta
    malos = [h.tema for h in calcular(inter).geometria if h.lugar == "Parámetros"]
    assert malos == ["Verde mínimo peatonal"]


def test_abre_archivos_de_la_version_1():
    datos = con_volumen().a_dict()
    datos["version"] = 1
    datos["parametros"]["v_entrada_peaton"] = 1.5
    assert Interseccion.de_dict(datos) == con_volumen()


@pytest.mark.parametrize("ciclo, estado", [(50, "Advertencia"), (90, "Cumple"),
                                           (130, "Advertencia"), (160, "Advertencia")])
def test_duracion_del_ciclo(ciclo, estado):
    inter = con_volumen(0.3)
    inter.parametros.metodo_ciclo, inter.parametros.ciclo_fijo = "fijo", ciclo
    res = calcular(inter)
    if res.optimo.plan.ciclo == ciclo:
        tema = [h for h in res.optimo.hallazgos if h.tema == "Duración del ciclo"]
        assert tema[0].estado == estado
    else:
        assert ciclo == 50 and res.optimo.plan.ciclo > ciclo


def test_puntos_de_conflicto_no_dependen_del_redondeo():
    """Mover un acceso una cantidad ínfima no puede cambiar los cruces ni los entretiempos."""
    base = Interseccion.abrir(DATOS / "interseccion_tipo.json")
    a = calcular(base)
    for delta in (1e-10, -1e-10, 3e-10):
        otra = Interseccion.abrir(DATOS / "interseccion_tipo.json")
        for acc in otra.accesos.values():
            acc.rumbo += delta
            acc.carriles[0].ancho += delta
        b = calcular(otra)
        assert [p.tipo for p in b.puntos] == [p.tipo for p in a.puntos]
        assert np.array_equal(a.entretiempos, b.entretiempos, equal_nan=True)
