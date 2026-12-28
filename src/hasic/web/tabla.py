"""Sustituto mínimo de pandas.DataFrame para el navegador.

Cubre solo lo que usan utils/tablas.py, pdf.py y excel.py, y evita descargar pandas al abrir la
página. tests/test_web.py comprueba que produce las mismas tablas que pandas.
"""

from __future__ import annotations


class DataFrame:
    def __init__(self, datos=(), index=None, columns=None, dtype=None):
        datos = list(datos)
        if datos and isinstance(datos[0], dict):
            self.columns = list(datos[0]) if columns is None else list(columns)
            filas = [[f[c] for c in self.columns] for f in datos]
        else:
            self.columns = list(columns if columns is not None else ())
            filas = [list(f) for f in datos]
        self.index = list(range(len(filas)) if index is None else index)
        if dtype is None and filas:  # como pandas: una columna de enteros y decimales es decimal
            filas = list(zip(*(_unificar(c) for c in zip(*filas))))
        self._filas = [tuple(f) for f in filas]

    def __len__(self) -> int:
        return len(self._filas)

    def __getitem__(self, columna) -> list:
        j = self.columns.index(columna)
        return [f[j] for f in self._filas]

    @property
    def empty(self) -> bool:
        return not self._filas or not self.columns

    def itertuples(self, index: bool = True):
        return iter([(i, *f) for i, f in zip(self.index, self._filas)] if index else self._filas)

    def reset_index(self, names: str = "index") -> DataFrame:
        return DataFrame([(i, *f) for i, f in zip(self.index, self._filas)],
                         columns=[names, *self.columns], dtype=object)


def _unificar(columna):
    tipos = {type(v) for v in columna}
    return [float(v) for v in columna] if tipos == {int, float} else columna
