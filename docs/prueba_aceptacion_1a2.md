# Prueba de aceptación, Fase 1A.2

Hecha el 2026-12-28 con HASIC 0.4.2 sobre `web/hasic.html`, abierta como archivo local, sin red, en Chromium sobre
Linux. No se probó en Windows. Se repite con `node tests/aceptacion_1a2.js <carpeta>`. Datos completos en
[`resultados.json`](img/aceptacion_1a2/resultados.json). Los volúmenes son inventados.

## Qué fallaba

Con un acceso a 45° junto a vías anchas, la versión 0.4.1 alejaba la cebra y las convergencias del cruce, por
dos causas:

- La curva de una esquina de 45° con radio de 6 m medía 14,5 m sobre cada vía, en vez de 6 m como en una
  esquina recta. Los giros a la derecha terminaban al final de esa curva, y ahí quedaba la M.
- Para que la cebra no se montara sobre las vecinas, se corría hasta donde la calzada dejaba de ensancharse:
  10 m más.

La isleta por fuera era la triangular de la prueba 1A.1, puesta a mano en la esquina: la aplicación no
revisaba si una isla quedaba fuera de la intersección.

## Resultado

Distancias al centro, en metros, con el acceso NE a 45°:

| | 0.4.1 | 0.4.2 | 0.4.2, carriles separados |
|---|---|---|---|
| Punto más lejano de la cebra 25 | 28,8 | 19,8 | 20,8 |
| Punto X o M más lejano | 26,3 | 18,1 | 19,8 |
| Puntos fuera del núcleo | | 0 de 181 | 0 de 164 con los peatonales |

En el caso con carriles separados, la calzada del NE se separa de la del Este a 16,0 m del centro; ese es el borde
del núcleo. La cebra va de 19,7 a 21,7 m y la línea de detención queda a 22,9 m.

| Revisión | Resultado |
|---|---|
| Cebras, líneas de detención y puntos X y M en el núcleo | Cumple. También en 12 geometrías al azar de las pruebas automáticas |
| Isla fuera de la intersección | Se rechaza al crearla o arrastrarla. Si viene en el archivo, «No cumple» |
| Carril con `5`, `1`, `9(1)` y `N>NE` | Advertencia arriba de los resultados, en el carril y en el diagnóstico |
| Caso con izquierda, directo y derecha separados, BRT y bici | [`cruce_carriles_separados.json`](../data/v2/cruce_carriles_separados.json). Ningún carril tiene más de tres movimientos |
| Cebra mínima | 2,00 m: Manual 2024, 3.18.5.1 (pág. 336) y tabla 6-2 (pág. 527). Las cebras nuevas miden 2,00 m |
| Guardar y recargar | Dibujo, JSON y cálculos idénticos |

| Caso | X | M | Ciclo (s) | Fases | Verdes (s) | Saturación | Incumplimientos |
|---|---|---|---|---|---|---|---|
| Un carril mixto por acceso | 151 | 30 | 190 | 7 | 33 / 11 / 23 / 17 / 33 / 14 / 25 | 0,93 | 5 |
| Carriles separados | 91 | 27 | 125 | 5 | 13 / 20 / 30 / 8 / 24 | 0,79 | 1 |

Los volúmenes de los dos casos son distintos, así que sus ciclos no se comparan entre sí. El incumplimiento que
queda es la velocidad de despeje de 7 m/s en giros cerrados, ya acordada.

## Archivos guardados con la 0.4.1

Guardaron el retranqueo de 10 m en la cebra de los accesos diagonales, y la 0.4.2 lo respeta porque es un dato del
proyecto. Para corregirlos, elija la cebra y escriba 2 en **Retranqueo**.

## Capturas

| | |
|---|---|
| Advertencia | ![Advertencia](img/aceptacion_1a2/01_advertencia_carril_compartido.png) |
| Carriles separados | ![Carriles separados](img/aceptacion_1a2/02_carriles_separados.png) |
| Puntos en el núcleo | ![Puntos](img/aceptacion_1a2/03_puntos_en_el_nucleo.png) |
| Tabla de conflictos | ![Conflictos](img/aceptacion_1a2/04_conflictos.png) |
