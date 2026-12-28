"""Pruebas de la interfaz sin pantalla."""

import os
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hasic.gui import edicion
from hasic.gui.ventana import Ventana

EJEMPLO = Path(__file__).parent.parent / "data" / "interseccion_tipo.json"


@pytest.fixture
def ventana():
    app = QApplication.instance() or QApplication([])
    v = Ventana()
    v.show()
    v.cargar(str(EJEMPLO))
    v.recalcular()
    app.processEvents()
    yield v
    v.estado.marcar_guardado("x")  # evita la pregunta de guardar al cerrar
    v.close()


def control(v, tipo, i=0):
    return next(c for c in v.lienzo.controles if (c.tipo, c.indice) == (tipo, i))


def arrastrar(v, c, dx, dy):
    """Arrastra un control dx, dy metros con eventos reales del ratón."""
    vista = v.lienzo
    ini = vista.mapFromScene(vista._qp((c.x, c.y)))
    fin = vista.mapFromScene(vista._qp((c.x + dx, c.y + dy)))
    QTest.mousePress(vista.viewport(), Qt.MouseButton.LeftButton, pos=ini)
    QTest.mouseMove(vista.viewport(), fin)
    QApplication.processEvents()
    QTest.mouseRelease(vista.viewport(), Qt.MouseButton.LeftButton, pos=fin)


def test_todas_las_pestanas(ventana):
    for plan in range(ventana.selector.count()):
        ventana.selector.setCurrentIndex(plan)
        for i in range(ventana.salida.count()):
            ventana.salida.setCurrentIndex(i)
            QApplication.processEvents()
    assert ventana.selector.itemText(ventana.selector.count() - 1) == "Plan existente"


def test_arrastrar_cebra_y_deshacer(ventana):
    acc = ventana.estado.inter.accesos["N"]
    assert ventana.estado.acceso == "N" and acc.cebra.ancho == 4
    arrastrar(ventana, control(ventana, "cebra"), 0, 2)
    assert ventana.estado.inter.accesos["N"].cebra.ancho == pytest.approx(6, abs=0.4)
    ventana.estado.mover_historia(-1)
    assert ventana.estado.inter.accesos["N"].cebra.ancho == 4
    assert not ventana.estado.sucio


@pytest.mark.parametrize("tipo, i, dx, dy, leer", [
    ("carril", 0, -0.5, 0, lambda a: a.carriles[0].ancho - 3.5),
    ("separador", 0, -0.5, 0, lambda a: a.separador - 4),
    ("salida", 0, 1, 0, lambda a: a.ancho_carril_salida - 3.8),
    ("detencion", 0, 0, 2, lambda a: a.distancia_detencion - 3.2),
    ("retranqueo", 0, 0, 1, lambda a: a.cebra.retranqueo - 3),
])
def test_controles(ventana, tipo, i, dx, dy, leer):
    c = control(ventana, tipo, i)
    ventana.lienzo.mover_control(c, np.array([c.x + dx, c.y + dy]))
    assert leer(ventana.estado.inter.accesos["N"]) == pytest.approx(0, abs=0.06)


def test_rumbo_no_cruza_vecinos(ventana):
    c = control(ventana, "rumbo")
    ventana.lienzo.mover_control(c, np.array([30.0, 60.0]))
    assert ventana.estado.inter.accesos["N"].rumbo == 25
    ventana.lienzo.mover_control(c, np.array([60.0, 5.0]))
    assert ventana.estado.inter.accesos["N"].rumbo == 25


def test_clic_selecciona_acceso(ventana):
    g = ventana.lienzo.geo.accesos["E"]
    p = ventana.lienzo.mapFromScene(ventana.lienzo._qp(g.punto(g.detencion + 5, 1)))
    QTest.mouseClick(ventana.lienzo.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(p))
    assert ventana.estado.acceso == "E"
    assert ventana.acceso.selector.currentData() == "E"


def test_quitar_y_agregar_acceso(ventana):
    inter = ventana.estado.inter
    edicion.quitar_acceso(inter, "S")
    ventana.estado.confirmar()
    ventana.recalcular()
    assert ventana.resultado is not None
    assert all(a != "S" for a, _ in inter.movimientos())
    edicion.agregar_acceso(inter, "S")
    ventana.estado.confirmar()
    ventana.recalcular()
    assert {"2", "6", "9(2)"} <= {c for g in ventana.resultado.grupos for c in g.codigos}


def test_editar_volumen_y_dato_invalido(ventana):
    panel = next(p for p in ventana.findChildren(object)
                 if type(p).__name__ == "PanelVolumenes")
    a, g = panel.filas[0]
    panel.tabla.item(0, 0).setText("123,5")
    assert ventana.estado.inter.accesos[a].volumenes[g].livianos == 123.5
    panel.tabla.item(0, 0).setText("abc")
    assert ventana.estado.inter.accesos[a].volumenes[g].livianos == 123.5
    assert panel.tabla.item(0, 0).text() == "123.5"


def test_error_en_plan_existente_no_impide_calcular(ventana):
    ventana.estado.inter.plan_existente[0].movimientos = ["99"]
    ventana.estado.confirmar()
    ventana.recalcular()
    assert "99" in ventana.aviso.text()
    assert ventana.resultado.optimo and not ventana.resultado.existente


def test_error_de_datos_se_muestra(ventana):
    ventana.estado.inter.accesos["N"].rumbo = 80
    ventana.estado.confirmar()
    ventana.recalcular()
    assert "30 grados" in ventana.aviso.text()
    assert ventana.resultado is None
