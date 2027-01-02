"""Formularios de entrada de datos."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.codificacion import NOMBRE_ACCESO, codigo
from ..core.modelo import TIPOS_VEHICULO, FaseManual, Volumen
from . import edicion
from .estado import Estado


class Panel(QScrollArea):
    """Formulario cuyos campos leen y escriben directamente en el modelo."""

    def __init__(self, estado: Estado):
        super().__init__()
        self.estado = estado
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        contenido = QWidget()
        self.columna = QVBoxLayout(contenido)
        self.setWidget(contenido)
        self._lectores = []
        self._cargando = False
        self.armar()
        self.columna.addStretch()
        self.refrescar()
        estado.cambiado.connect(self.refrescar)
        estado.reemplazado.connect(self.refrescar)
        estado.seleccion.connect(lambda _: self.refrescar())

    def armar(self) -> None:
        raise NotImplementedError

    def refrescar(self) -> None:
        self._cargando = True
        for leer in self._lectores:
            leer()
        self._cargando = False

    def grupo(self, titulo: str) -> QFormLayout:
        caja = QGroupBox(titulo)
        forma = QFormLayout(caja)
        forma.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.columna.addWidget(caja)
        return forma

    def _escribir(self, objeto, campo, valor):
        if not self._cargando:
            setattr(objeto(), campo, valor)
            self.estado.confirmar()

    def numero(self, forma, titulo, objeto, campo, minimo, maximo, dec=2, unidad="", paso=None, ayuda=""):
        w = QDoubleSpinBox()
        w.setRange(minimo, maximo)
        w.setDecimals(dec)
        w.setSingleStep(paso or 10**-dec * (10 if dec else 1))
        w.setSuffix(f" {unidad}" if unidad else "")
        w.setKeyboardTracking(False)
        w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        w.wheelEvent = lambda e: e.ignore()  # la rueda desplaza el formulario
        w.setToolTip(ayuda)
        entero = isinstance(getattr(objeto(), campo), int) and dec == 0
        w.valueChanged.connect(lambda v: self._escribir(objeto, campo, int(v) if entero else v))
        self._lectores.append(lambda: w.setValue(getattr(objeto(), campo)))
        forma.addRow(titulo, w)
        return w

    def casilla(self, forma, titulo, objeto, campo, ayuda=""):
        w = QCheckBox(titulo)
        w.setToolTip(ayuda)
        w.toggled.connect(lambda v: self._escribir(objeto, campo, v))
        self._lectores.append(lambda: w.setChecked(getattr(objeto(), campo)))
        forma.addRow(w)
        return w

    def texto(self, forma, titulo, objeto, campo):
        w = QLineEdit()
        w.editingFinished.connect(lambda: self._escribir(objeto, campo, w.text()))
        self._lectores.append(lambda: w.setText(getattr(objeto(), campo)))
        forma.addRow(titulo, w)

    def lista(self, forma, titulo, objeto, campo, opciones: dict):
        w = QComboBox()
        for valor, rotulo in opciones.items():
            w.addItem(rotulo, valor)
        w.wheelEvent = lambda e: e.ignore()
        w.currentIndexChanged.connect(lambda i: self._escribir(objeto, campo, w.itemData(i)))
        self._lectores.append(lambda: w.setCurrentIndex(w.findData(getattr(objeto(), campo))))
        forma.addRow(titulo, w)


class PanelProyecto(Panel):
    def armar(self):
        def inter():
            return self.estado.inter

        f = self.grupo("Identificación")
        for titulo, campo in [("Nombre", "nombre"), ("Ciudad", "ciudad"), ("Analista", "analista"),
                              ("Fecha", "fecha"), ("Periodo", "periodo")]:
            self.texto(f, titulo, inter, campo)
        notas = QPlainTextEdit()
        notas.setMaximumHeight(110)
        notas.focusOutEvent = lambda e: (
            QPlainTextEdit.focusOutEvent(notas, e),
            self._escribir(inter, "notas", notas.toPlainText()),
        )[0]
        self._lectores.append(lambda: notas.setPlainText(inter().notas))
        f.addRow("Notas", notas)
        f = self.grupo("Señalización de la intersección")
        self.casilla(f, "Demarcación No Bloquear Cruce", inter, "demarcacion_no_bloquear")
        self.casilla(f, "Señal vertical SR-47", inter, "senal_sr47")


class PanelAcceso(Panel):
    """Datos del acceso seleccionado en el dibujo."""

    def armar(self):
        def acc():
            return self.estado.inter.accesos[self.estado.acceso]

        def cebra():
            return acc().cebra

        self.selector = QComboBox()
        self.selector.activated.connect(
            lambda i: self.estado.seleccionar(self.selector.itemData(i))
        )
        self._lectores.append(self._llenar_selector)
        self.columna.addWidget(self.selector)

        f = self.grupo("Carriles de entrada, del separador al andén")
        self.tabla = QTableWidget(0, 2)
        self.tabla.setHorizontalHeaderLabels(["Ancho (m)", "Movimientos"])
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tabla.setMinimumHeight(130)
        self.tabla.cellChanged.connect(self._ancho_carril)
        self._lectores.append(self._llenar_carriles)
        f.addRow(self.tabla)
        fila = QHBoxLayout()
        for texto, funcion in [("Agregar carril", edicion.agregar_carril),
                               ("Quitar carril", edicion.quitar_carril)]:
            b = QPushButton(texto)
            b.clicked.connect(lambda _, fn=funcion: self._editar(fn))
            fila.addWidget(b)
        f.addRow(fila)
        nota = QLabel("Los movimientos se cambian con clic derecho sobre el carril en el dibujo.")
        nota.setWordWrap(True)
        f.addRow(nota)

        f = self.grupo("Calzada")
        salidas = QDoubleSpinBox()
        salidas.setDecimals(0)
        salidas.setRange(0, 6)
        salidas.setKeyboardTracking(False)
        salidas.valueChanged.connect(
            lambda v: self._cargando
            or self._editar(lambda i, a: edicion.cambiar_salidas(i, a, int(v)))
        )
        self._lectores.append(lambda: salidas.setValue(acc().carriles_salida))
        f.addRow("Carriles de salida", salidas)
        self.numero(f, "Ancho por carril de salida", acc, "ancho_carril_salida", 2, 7, unidad="m")
        self.numero(f, "Separador", acc, "separador", 0, 30, unidad="m")
        self.numero(f, "Radio de esquina", acc, "radio_esquina", 0, 40, 1, "m", 0.5,
                    "Esquina a la derecha de quien entra por este acceso")
        self.numero(f, "Velocidad", acc, "velocidad", 10, 100, 0, "km/h", 5)
        self.numero(f, "Pendiente", acc, "pendiente", -15, 15, 1, "%", 0.5,
                    "Positiva si el vehículo sube al llegar a la intersección")

        f = self.grupo("Operación")
        self.numero(f, "Tipo de llegada", acc, "tipo_llegada", 1, 6, 0,
                    ayuda="1: grupos densos en rojo; 3: al azar; 5: grupos densos en verde")
        self.numero(f, "Cola inicial por carril", acc, "cola_inicial", 0, 500, 0, "veh")
        self.numero(f, "Saturación de la intersección anterior", acc, "saturacion_aguas_arriba", 0, 1, 2, "", 0.05)
        self.casilla(f, "Estacionamiento junto al carril derecho", acc, "estacionamiento")
        self.numero(f, "Maniobras de estacionamiento", acc, "maniobras", 0, 180, 0, "por hora")
        self.numero(f, "Buses que paran en la esquina", acc, "buses_paradero", 0, 250, 0, "por hora")

        f = self.grupo("Cruce peatonal")
        self.casilla(f, "Tiene cebra", cebra, "existe")
        self.numero(f, "Ancho de la cebra", cebra, "ancho", 1, 12, unidad="m")
        self.auto = QCheckBox("Medir la longitud sobre el dibujo")
        self.auto.toggled.connect(self._longitud_automatica)
        f.addRow(self.auto)
        self.largo = QDoubleSpinBox()
        self.largo.setRange(1, 80)
        self.largo.setSuffix(" m")
        self.largo.setKeyboardTracking(False)
        self.largo.valueChanged.connect(lambda v: self._escribir(cebra, "longitud", v))
        f.addRow("Longitud del cruce", self.largo)
        self._lectores.append(self._leer_longitud)
        self.numero(f, "Retranqueo", cebra, "retranqueo", 0, 15, 2, "m", 0.1,
                    "Del borde de la calzada que se cruza al inicio de la cebra")
        self.numero(f, "Volumen peatonal", cebra, "volumen", 0, 20000, 0, "peat/h", 10)
        self.casilla(f, "El separador sirve de refugio", cebra, "refugio")

        f = self.grupo("Semáforos y señales")
        self.numero(f, "Caras vehiculares", acc, "caras_semaforo", 0, 8, 0)
        self.numero(f, "Caras peatonales", cebra, "caras_peatonales", 0, 8, 0)
        self.numero(f, "Línea de detención a cebra", acc, "distancia_detencion", 0, 15, 2, "m", 0.1)
        self.numero(f, "Ancho de la línea", acc, "ancho_linea_detencion", 0.1, 1, 2, "m", 0.05)
        self.sp23 = QDoubleSpinBox()
        self.sp23.setRange(0, 500)
        self.sp23.setDecimals(0)
        self.sp23.setSuffix(" m")
        self.sp23.setSpecialValueText("No hay")
        self.sp23.setKeyboardTracking(False)
        self.sp23.valueChanged.connect(lambda v: self._escribir(acc, "distancia_sp23", v or None))
        self._lectores.append(lambda: self.sp23.setValue(acc().distancia_sp23 or 0))
        f.addRow("Distancia de la señal SP-23", self.sp23)

    def _editar(self, funcion):
        funcion(self.estado.inter, self.estado.acceso)
        self.estado.confirmar()

    def _llenar_selector(self):
        self.selector.clear()
        for a in self.estado.inter.accesos:
            self.selector.addItem(f"Acceso {NOMBRE_ACCESO[a]}", a)
        self.selector.setCurrentIndex(self.selector.findData(self.estado.acceso))

    def _llenar_carriles(self):
        a = self.estado.acceso
        carriles = self.estado.inter.accesos[a].carriles
        self.tabla.setRowCount(len(carriles))
        for i, c in enumerate(carriles):
            self.tabla.setItem(i, 0, QTableWidgetItem(f"{c.ancho:.2f}"))
            giros = QTableWidgetItem(", ".join(codigo(a, g) for g in c.giros))
            giros.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.tabla.setItem(i, 1, giros)

    def _ancho_carril(self, fila, columna):
        if self._cargando or columna:
            return
        v = _a_numero(self.tabla.item(fila, 0).text())
        if v is not None and 2 <= v <= 7:
            self.estado.inter.accesos[self.estado.acceso].carriles[fila].ancho = v
            self.estado.confirmar()
        self.refrescar()

    def _leer_longitud(self):
        from ..core.geometria import Geometria

        a = self.estado.acceso
        c = self.estado.inter.accesos[a].cebra
        self.auto.setChecked(c.longitud is None)
        self.largo.setEnabled(c.longitud is not None)
        medida = Geometria(self.estado.inter).accesos[a].longitud_cebra
        self.largo.setValue(c.longitud or medida)

    def _longitud_automatica(self, automatica):
        if not self._cargando:
            cebra = self.estado.inter.accesos[self.estado.acceso].cebra
            cebra.longitud = None if automatica else round(self.largo.value(), 2)
            self.estado.confirmar()


class TablaPegable(QTableWidget):
    """Tabla que acepta un bloque copiado de Excel con Ctrl+V."""

    def keyPressEvent(self, e):
        if not e.matches(QKeySequence.StandardKey.Paste):
            super().keyPressEvent(e)
            return
        f0, c0 = max(0, self.currentRow()), max(0, self.currentColumn())
        for f, linea in enumerate(QApplication.clipboard().text().splitlines()):
            for c, valor in enumerate(linea.split("\t")):
                celda = self.item(f0 + f, c0 + c)
                if celda and celda.flags() & Qt.ItemFlag.ItemIsEditable:
                    celda.setText(valor.strip())


class PanelVolumenes(Panel):
    COLUMNAS = (*TIPOS_VEHICULO, "fhp")

    def armar(self):
        self.columna.addWidget(QLabel(
            "Vehículos por hora. Puede pegar un bloque copiado de Excel."
        ))
        self.tabla = TablaPegable(0, len(self.COLUMNAS) + 1)
        self.tabla.setHorizontalHeaderLabels(
            ["Livianos", "Buses", "Camiones", "Motos", "Bicis", "FHP", "Total"]
        )
        self.tabla.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents)
        self.tabla.setMinimumHeight(420)
        self.tabla.cellChanged.connect(self._celda)
        self._lectores.append(self._llenar)
        self.columna.addWidget(self.tabla)

    def _llenar(self):
        inter = self.estado.inter
        self.filas = inter.movimientos()
        self.tabla.setRowCount(len(self.filas))
        self.tabla.setVerticalHeaderLabels([
            f"{codigo(a, g)}  {a}→{edicion.destino(a, g)}" for a, g in self.filas
        ])
        for i, (a, g) in enumerate(self.filas):
            v = inter.accesos[a].volumenes.get(g, Volumen())
            for j, campo in enumerate(self.COLUMNAS):
                self.tabla.setItem(i, j, QTableWidgetItem(f"{getattr(v, campo):g}"))
            total = QTableWidgetItem(f"{v.total:g}")
            total.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.tabla.setItem(i, len(self.COLUMNAS), total)

    def _celda(self, i, j):
        if self._cargando or j >= len(self.COLUMNAS):
            return
        a, g = self.filas[i]
        n = _a_numero(self.tabla.item(i, j).text())
        campo = self.COLUMNAS[j]
        valido = n is not None and (0 < n <= 1 if campo == "fhp" else n >= 0)
        if valido:
            vols = self.estado.inter.accesos[a].volumenes
            setattr(vols.setdefault(g, Volumen()), campo, n)
            self.estado.confirmar()
        self.refrescar()


class PanelParametros(Panel):
    def armar(self):
        def par():
            return self.estado.inter.parametros

        f = self.grupo("Organización de fases")
        self.casilla(f, "Izquierda permisiva (cede ante el directo opuesto)", par,
                     "izquierda_permisiva",
                     "El Manual 2024 (4.4.1) exige flecha verde en vías de doble sentido")
        self.casilla(f, "Giros junto con peatones paralelos", par, "giro_con_peatones",
                     "Los vehículos que giran ceden el paso a los peatones de la cebra de salida")
        self.casilla(f, "Fase peatonal exclusiva (todo rojo vehicular)", par,
                     "fase_peatonal_exclusiva")
        self.numero(f, "Máximo de fases", par, "max_fases", 2, 6, 0)

        f = self.grupo("Ciclo y verdes")
        self.lista(f, "Método", par, "metodo_ciclo", {
            "webster": "Webster, mínima demora", "rilsa": "RILSA, saturación objetivo",
            "fijo": "Ciclo fijo"})
        self.numero(f, "Ciclo fijo", par, "ciclo_fijo", 20, 240, 0, "s", 5)
        self.numero(f, "Ciclo mínimo", par, "ciclo_minimo", 20, 120, 0, "s", 5)
        self.numero(f, "Ciclo máximo", par, "ciclo_maximo", 60, 240, 0, "s", 5)
        self.numero(f, "Redondear a múltiplos de", par, "multiplo_ciclo", 1, 10, 0, "s")
        self.numero(f, "Saturación objetivo", par, "saturacion_objetivo", 0.5, 1, 2, "", 0.05)
        self.numero(f, "Verde mínimo vehicular", par, "verde_minimo_vehicular", 5, 30, 0, "s")
        self.numero(f, "Verde mínimo peatonal", par, "verde_minimo_peatonal", 4, 30, 0, "s")
        self.numero(f, "Pérdida al arranque", par, "perdida_arranque", 0, 6, 0, "s")
        self.numero(f, "Ganancia en amarillo", par, "ganancia_amarillo", 0, 6, 0, "s")

        f = self.grupo("Entretiempos (Manual 2024, 4.4.4, y RILSA 2.5)")
        self.lista(f, "Amarillo", par, "metodo_amarillo", {
            "rilsa": "RILSA, por velocidad", "cinematico": "Reacción y frenado"})
        self.numero(f, "Tiempo de reacción", par, "tiempo_reaccion", 0.5, 3, 1, "s")
        self.numero(f, "Desaceleración", par, "desaceleracion", 1.5, 4.5, 1, "m/s²")
        self.numero(f, "Rojo y amarillo", par, "rojo_amarillo", 0, 3, 0, "s",
                    ayuda="Aviso antes del verde. Se muestra dentro del entretiempo.")
        self.numero(f, "Sobrepaso, directo", par, "sobrepaso_directo", 0, 6, 1, "s")
        self.numero(f, "Sobrepaso, giros", par, "sobrepaso_giro", 0, 6, 1, "s")
        self.numero(f, "Sobrepaso, bicicletas", par, "sobrepaso_bicicleta", 0, 6, 1, "s")
        self.numero(f, "Sobrepaso, peatones", par, "sobrepaso_peaton", 0, 6, 1, "s")
        self.numero(f, "Despeje, directo", par, "v_despeje_directo", 3, 20, 1, "m/s")
        self.numero(f, "Despeje, giros", par, "v_despeje_giro", 2, 15, 1, "m/s")
        self.numero(f, "Despeje, giros cerrados", par, "v_despeje_giro_cerrado", 2, 15, 1, "m/s",
                    ayuda="Radio menor a 10 m. El Manual 2024 (4.4.4) fija 5 m/s")
        self.numero(f, "Longitud del vehículo", par, "longitud_vehiculo", 0, 25, 1, "m")
        self.numero(f, "Velocidad de entrada", par, "v_entrada_vehiculo", 10, 80, 1, "km/h", 1,
                    "25,2 km/h (7 m/s) en el Manual 2024; 40 km/h en RILSA")
        self.numero(f, "Velocidad del peatón", par, "v_peaton", 0.6, 1.5, 2, "m/s", 0.05)
        self.casilla(f, "Calcular el despeje de las bicicletas", par, "despeje_bicicletas",
                     "Desactívela solo si los ciclistas tienen semáforo propio")
        self.numero(f, "Despeje, bicicletas", par, "v_despeje_bicicleta", 1, 10, 1, "m/s")

        f = self.grupo("Demanda y capacidad")
        self.lista(f, "Capacidad", par, "metodo_capacidad", {
            "webster": "Radios de giro (Webster)", "ajustada": "Saturación ajustada (Ingeniería de Tránsito)"})
        for t in TIPOS_VEHICULO:
            self.numero(f, f"Equivalencia, {t}", par, f"eq_{t}", 0, 6, 2)
        self.numero(f, "Equivalencia, izquierda opuesta", par, "eq_izquierda_opuesta", 1, 5, 2)
        self.numero(f, "Saturación base por carril", par, "saturacion_base", 800, 2400, 0,
                    "ADE/hv", 50)
        self.numero(f, "Factor del sitio", par, "factor_sitio", 0.5, 1.2, 2, "", 0.05,
                    "1,20 bueno; 1,00 promedio; 0,85 pobre")


class PanelPlan(Panel):
    """Plan existente que se compara con los calculados."""

    def armar(self):
        texto = QLabel(
            "Ingrese las fases del plan que opera hoy para revisar su seguridad y compararlo. "
            "Escriba los movimientos separados por comas, por ejemplo: 1, 9(1), 2, 9(2), 23, 24."
        )
        texto.setWordWrap(True)
        self.columna.addWidget(texto)
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(["Movimientos", "Verde", "Amarillo", "Todo rojo"])
        self.tabla.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents)
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setMinimumHeight(220)
        self.tabla.cellChanged.connect(self._celda)
        self._lectores.append(self._llenar)
        self.columna.addWidget(self.tabla)
        fila = QHBoxLayout()
        for texto, funcion in [("Agregar fase", self._agregar), ("Quitar fase", self._quitar)]:
            b = QPushButton(texto)
            b.clicked.connect(funcion)
            fila.addWidget(b)
        self.columna.addLayout(fila)

    def _llenar(self):
        plan = self.estado.inter.plan_existente
        self.tabla.setRowCount(len(plan))
        for i, f in enumerate(plan):
            valores = [", ".join(f.movimientos), f"{f.verde:g}", f"{f.amarillo:g}", f"{f.todo_rojo:g}"]
            for j, v in enumerate(valores):
                self.tabla.setItem(i, j, QTableWidgetItem(v))

    def _celda(self, i, j):
        if self._cargando:
            return
        fase, texto = self.estado.inter.plan_existente[i], self.tabla.item(i, j).text()
        if j == 0:
            fase.movimientos = [m.strip() for m in texto.split(",") if m.strip()]
        else:
            n = _a_numero(texto)
            if n is not None and n >= 0:
                setattr(fase, ("verde", "amarillo", "todo_rojo")[j - 1], n)
        self.estado.confirmar()
        self.refrescar()

    def _agregar(self):
        a, g = self.estado.inter.movimientos()[0]
        giros = next(c.giros for c in self.estado.inter.accesos[a].carriles if g in c.giros)
        self.estado.inter.plan_existente.append(FaseManual([codigo(a, x) for x in giros]))
        self.estado.confirmar()

    def _quitar(self):
        i = self.tabla.currentRow()
        if i < 0:
            QMessageBox.information(self, "Plan existente", "Seleccione la fase que quiere quitar.")
            return
        del self.estado.inter.plan_existente[i]
        self.estado.confirmar()


def _a_numero(texto: str) -> float | None:
    """Acepta coma o punto decimal."""
    try:
        n = float(texto.strip().replace(",", "."))
    except ValueError:
        return None
    return n if abs(n) < 1e9 else None  # descarta también nan
