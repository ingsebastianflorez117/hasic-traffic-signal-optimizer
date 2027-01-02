"""Ventana principal."""

from __future__ import annotations

import io
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.modelo import ErrorDeDatos, Interseccion, interseccion_nueva
from ..core.motor import Resultado, calcular
from ..utils import graficos, tablas
from . import paneles
from .estado import Estado
from .lienzo import Lienzo

ESPERA_CALCULO = 400  # ms sin cambios antes de recalcular
FONDO = {
    "X": "#F4C7C3", "P": "#FCE8B2", "—": "#E6E8EB",
    "No cumple": "#F4C7C3", "Advertencia": "#FCE8B2", "Cumple": "#CFE8D5",
}


class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.estado = Estado()
        self.resultado: Resultado | None = None
        self.resize(1360, 820)

        self.lienzo = Lienzo(self.estado)
        self.acceso = paneles.PanelAcceso(self.estado)
        self.lienzo.editado.connect(self.acceso.refrescar)
        entrada = QTabWidget()
        entrada.addTab(self.acceso, "Acceso")
        entrada.addTab(paneles.PanelVolumenes(self.estado), "Volúmenes")
        entrada.addTab(paneles.PanelParametros(self.estado), "Parámetros")
        entrada.addTab(paneles.PanelPlan(self.estado), "Plan existente")
        entrada.addTab(paneles.PanelProyecto(self.estado), "Proyecto")
        entrada.setMinimumWidth(460)

        self.salida = QTabWidget()
        self.salida.addTab(self._pagina_dibujo(), "Dibujo")
        self.paginas = {}
        for nombre in ("Diagnóstico", "Conflictos", "Entretiempos", "Fases", "Planeamiento",
                       "Desempeño", "Contraste", "Alternativas"):
            zona = QScrollArea()
            zona.setWidgetResizable(True)
            self.paginas[nombre] = zona
            self.salida.addTab(zona, nombre)
        self.salida.currentChanged.connect(lambda _: self._mostrar_pagina())

        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        self.aviso.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.selector = QComboBox()
        self.selector.currentIndexChanged.connect(lambda _: self._cambio_de_plan())
        barra = QHBoxLayout()
        barra.addWidget(QLabel("Plan:"))
        barra.addWidget(self.selector)
        barra.addWidget(self.aviso, 1)
        derecha = QWidget()
        col = QVBoxLayout(derecha)
        col.addLayout(barra)
        col.addWidget(self.salida)
        divisor = QSplitter()
        divisor.addWidget(entrada)
        divisor.addWidget(derecha)
        divisor.setStretchFactor(1, 1)
        divisor.setSizes([470, 890])
        self.setCentralWidget(divisor)

        self._menus()
        self.reloj = QTimer(self, singleShot=True, interval=ESPERA_CALCULO)
        self.reloj.timeout.connect(self.recalcular)
        self.estado.cambiado.connect(self._hubo_cambio)
        self.estado.reemplazado.connect(self._hubo_cambio)
        self.recalcular()

    # --- construcción ------------------------------------------------------------------
    def _pagina_dibujo(self) -> QWidget:
        pagina = QWidget()
        col = QVBoxLayout(pagina)
        fila = QHBoxLayout()
        ver = QCheckBox("Mostrar trayectorias y puntos de conflicto")
        ver.toggled.connect(self._ver_conflictos)
        ajustar = QPushButton("Ajustar vista")
        ajustar.clicked.connect(self.lienzo.ajustar_vista)
        ayuda = QLabel(
            "Clic: seleccionar acceso.  Arrastrar cuadros azules: medidas.  "
            "Clic derecho: carriles, accesos e islas."
        )
        for w in (ver, ajustar, ayuda):
            fila.addWidget(w)
        fila.addStretch()
        col.addLayout(fila)
        col.addWidget(self.lienzo, 1)
        return pagina

    def _menus(self) -> None:
        def accion(menu, texto, funcion, atajo=None):
            a = QAction(texto, self)
            if atajo:
                a.setShortcut(QKeySequence(atajo))
            a.triggered.connect(lambda: funcion())
            menu.addAction(a)

        m = self.menuBar().addMenu("&Archivo")
        accion(m, "Nueva intersección", self.nueva, "Ctrl+N")
        accion(m, "Abrir…", self.abrir, "Ctrl+O")
        accion(m, "Guardar", self.guardar, "Ctrl+S")
        accion(m, "Guardar como…", self.guardar_como, "Ctrl+Shift+S")
        m.addSeparator()
        accion(m, "Exportar informe PDF…", lambda: self.exportar("pdf"), "Ctrl+P")
        accion(m, "Exportar planeamiento PDF…", lambda: self.exportar("planeamiento"))
        accion(m, "Exportar a Excel…", lambda: self.exportar("xlsx"), "Ctrl+E")
        accion(m, "Exportar .sig de Vissim…", lambda: self.exportar("sig"))
        m.addSeparator()
        accion(m, "Salir", self.close, "Ctrl+Q")
        m = self.menuBar().addMenu("&Editar")
        accion(m, "Deshacer", lambda: self.estado.mover_historia(-1), "Ctrl+Z")
        accion(m, "Rehacer", lambda: self.estado.mover_historia(1), "Ctrl+Y")
        m = self.menuBar().addMenu("&Calcular")
        accion(m, "Recalcular", self.recalcular, "F5")

    # --- cálculo -------------------------------------------------------------------------
    def _hubo_cambio(self) -> None:
        self._titulo()
        self.reloj.start()

    def _titulo(self) -> None:
        nombre = Path(self.estado.ruta).name if self.estado.ruta else "Sin guardar"
        self.setWindowTitle(f"{nombre}{' *' if self.estado.sucio else ''} - HASIC")

    def recalcular(self) -> None:
        self.reloj.stop()
        self._titulo()
        previo = self.selector.currentText()
        self.resultado, error = None, ""
        try:
            self.resultado = calcular(self.estado.inter)
        except ErrorDeDatos as e:
            error = str(e)
        self.selector.blockSignals(True)
        self.selector.clear()
        if self.resultado:
            for i, ev in enumerate(self.resultado.planes, 1):
                nota = " (recomendado)" if i == 1 else ""
                self.selector.addItem(f"Alternativa {i}{nota}", ev)
            if self.resultado.existente:
                self.selector.addItem("Plan existente", self.resultado.existente)
            self.selector.setCurrentIndex(max(0, self.selector.findText(previo)))
        self.selector.blockSignals(False)
        self._cambio_de_plan(error)

    @property
    def plan(self):
        return self.selector.currentData()

    def _cambio_de_plan(self, error: str = "") -> None:
        self.pendientes = set(self.paginas)
        ev = self.plan
        if error:
            texto, color = error, "#b42318"
        elif ev is None:
            texto = "Ninguna secuencia cumple los mínimos. Revise los movimientos y el máximo de fases."
            color = "#b42318"
        else:
            incumple = sum(h.estado == "No cumple" for h in self.resultado.geometria + ev.hallazgos)
            texto = (
                f"Ciclo {ev.plan.ciclo:.0f} s, {len(ev.plan.fases)} fases, saturación "
                f"{ev.saturacion:.2f}, demora {ev.demora:.0f} s/veh, nivel {ev.nivel}. "
                f"{incumple} incumplimientos en el diagnóstico."
            )
            malo = ev.fallas or ev.saturacion > 1 or self.resultado.error_existente
            if self.resultado.error_existente:
                texto += "\n" + self.resultado.error_existente
            color = "#b42318" if malo else "#1f2328"
        self.aviso.setText(texto)
        self.aviso.setStyleSheet(f"color: {color}")
        self._mostrar_pagina()

    # --- resultados ------------------------------------------------------------------------
    def _mostrar_pagina(self) -> None:
        """Dibuja la pestaña visible solo si cambió desde la última vez."""
        nombre = self.salida.tabText(self.salida.currentIndex())
        if nombre not in getattr(self, "pendientes", ()):
            return
        self.pendientes.discard(nombre)
        contenido = QWidget()
        col = QVBoxLayout(contenido)
        if self.resultado:
            for w in self._contenido(nombre, self.resultado, self.plan):
                col.addWidget(w)
        else:
            col.addWidget(QLabel("Corrija los datos para ver los resultados."))
        col.addStretch()
        self.paginas[nombre].setWidget(contenido)

    def _contenido(self, nombre, res, ev) -> list[QWidget]:
        if nombre == "Diagnóstico":
            lista = res.geometria + (ev.hallazgos if ev else [])
            orden = {"No cumple": 0, "Advertencia": 1, "Cumple": 2}
            return [_tabla(tablas.hallazgos(sorted(lista, key=lambda h: orden[h.estado])), (3, 4))]
        if nombre == "Conflictos":
            return [
                _titulo("X: exige fases separadas. P: permitido cediendo el paso."),
                _tabla(tablas.matriz_conflictos(res), indice=True),
                _figura(graficos.figura_planta(res.geo, res.puntos), 620),
            ]
        if nombre == "Entretiempos":
            return [
                _titulo("Segundos desde el fin del verde de la fila hasta el verde de la columna"),
                _tabla(tablas.matriz_entretiempos(res), indice=True),
                _titulo("Cálculo que rige en cada par"),
                _tabla(tablas.detalle_entretiempos(res)),
            ]
        if nombre == "Alternativas":
            return [_tabla(tablas.alternativas(res), (9,))]
        if not ev:
            return [QLabel("No hay un plan para mostrar.")]
        if nombre == "Fases":
            return [_figura(graficos.figura_fases(res, ev)), _figura(graficos.figura_tiempos(res, ev))]
        if nombre == "Contraste":
            return [w for s in tablas.contraste(res, ev)
                    for w in (_titulo(s.titulo), _nota(s.nota), _tabla(s.tabla, (1,)))]
        if nombre == "Planeamiento":
            return [
                _titulo(f"Ciclo total: {ev.plan.ciclo:.0f} s"),
                _tabla(tablas.planeamiento(res, ev), (1,)),
                _titulo("Tiempos por grupo semafórico"),
                _tabla(tablas.grupos(res, ev), (1,)),
            ]
        return [
            _tabla(tablas.desempeno(res, ev)), _titulo("Carga por carril"), _tabla(tablas.carriles(res))
        ]

    def _ver_conflictos(self, ver: bool) -> None:
        self.lienzo.ver_conflictos = ver
        self.lienzo.redibujar()

    # --- archivos -----------------------------------------------------------------------------
    def nueva(self) -> None:
        if self._puede_descartar():
            self.estado.abrir(interseccion_nueva(), None)

    def abrir(self) -> None:
        if self._puede_descartar():
            ruta, _ = QFileDialog.getOpenFileName(self, "Abrir", "", "Intersección HASIC (*.json)")
            if ruta:
                self.cargar(ruta)

    def cargar(self, ruta: str) -> None:
        try:
            inter = Interseccion.abrir(ruta)
            inter.validar()
        except (ErrorDeDatos, OSError) as e:
            QMessageBox.critical(self, "No se pudo abrir", str(e))
            return
        self.estado.abrir(inter, ruta)

    def guardar(self) -> bool:
        return self._guardar_en(self.estado.ruta) if self.estado.ruta else self.guardar_como()

    def guardar_como(self) -> bool:
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar", "interseccion.json", "Intersección HASIC (*.json)")
        return bool(ruta) and self._guardar_en(ruta if ruta.endswith(".json") else ruta + ".json")

    def _guardar_en(self, ruta: str) -> bool:
        try:
            self.estado.inter.guardar(ruta)
        except OSError as e:
            QMessageBox.critical(self, "No se pudo guardar", str(e))
            return False
        self.estado.marcar_guardado(ruta)
        self._titulo()
        return True

    def exportar(self, tipo: str) -> None:
        self.recalcular()
        if not self.resultado:
            QMessageBox.warning(self, "Exportar", "Corrija los datos antes de exportar.")
            return
        nombre = {"pdf": "Informe PDF (*.pdf)", "planeamiento": "Planeamiento PDF (*.pdf)", "xlsx": "Libro de Excel (*.xlsx)", "sig": "Programa de señales de Vissim (*.sig)"}[tipo]
        ext = "pdf" if tipo == "planeamiento" else tipo
        archivo = {"sig": "programa", "planeamiento": "planeamiento"}.get(tipo, "informe")
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar", f"{archivo}.{ext}", nombre)
        if not ruta:
            return
        ruta = ruta if ruta.lower().endswith(f".{ext}") else f"{ruta}.{ext}"
        from ..utils.excel import exportar_excel
        from ..utils.pdf import exportar_pdf
        from ..utils.planeamiento import exportar_planeamiento
        from ..utils.vissim import exportar_sig

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            {"pdf": exportar_pdf, "xlsx": exportar_excel, "sig": exportar_sig, "planeamiento": exportar_planeamiento}[tipo](self.resultado, ruta, self.plan)
        except (OSError, ErrorDeDatos) as e:
            QMessageBox.critical(self, "No se pudo exportar", str(e))
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Exportado: {ruta}", 8000)

    def _puede_descartar(self) -> bool:
        if not self.estado.sucio:
            return True
        b = QMessageBox.StandardButton
        r = QMessageBox.question(
            self, "Cambios sin guardar", "¿Guardar los cambios antes de continuar?",
            b.Save | b.Discard | b.Cancel)
        return self.guardar() if r == b.Save else r == b.Discard

    def closeEvent(self, e) -> None:
        if self._puede_descartar():
            e.accept()
        else:
            e.ignore()


def _titulo(texto: str) -> QLabel:
    w = QLabel(texto)
    w.setStyleSheet("font-weight: bold; padding-top: 6px")
    return w


def _nota(texto: str) -> QLabel:
    w = QLabel(texto)
    w.setWordWrap(True)
    return w


def _figura(fig, ancho: int | None = None) -> QWidget:
    """Muestra una figura como imagen, con la nitidez que pida la pantalla."""
    escala = QApplication.primaryScreen().devicePixelRatio()
    ppp = (ancho or 900) / fig.get_size_inches()[0]
    memoria = io.BytesIO()
    fig.savefig(memoria, format="png", dpi=ppp * escala)
    imagen = QPixmap()
    imagen.loadFromData(memoria.getvalue())
    imagen.setDevicePixelRatio(escala)
    w = QLabel()
    w.setPixmap(imagen)
    return w


def _tabla(df, anchas: tuple[int, ...] = (), indice: bool = False) -> QTableWidget:
    w = QTableWidget(len(df), len(df.columns))
    w.setHorizontalHeaderLabels([str(c) for c in df.columns])
    w.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    if indice:
        w.setVerticalHeaderLabels([str(i) for i in df.index])
    else:
        w.verticalHeader().hide()
    for i, fila in enumerate(df.itertuples(index=False)):
        for j, v in enumerate(fila):
            celda = QTableWidgetItem(str(v))
            if indice:
                celda.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if v in FONDO:
                celda.setBackground(QColor(FONDO[v]))
                celda.setForeground(QColor("#1f2328"))
            w.setItem(i, j, celda)
    cab = w.horizontalHeader()
    cab.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    if anchas:
        for c in anchas:
            cab.setSectionResizeMode(c, QHeaderView.ResizeMode.Stretch)
        w.setWordWrap(True)
        w.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    alto = cab.sizeHint().height() + sum(max(w.rowHeight(i), 30) for i in range(len(df))) + 24
    w.setMinimumHeight(min(alto, 640))
    return w


def ejecutar(archivo: str | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("HASIC")
    ventana = Ventana()
    if archivo:
        ventana.cargar(archivo)
    ventana.show()
    return app.exec()
