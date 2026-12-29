# Prueba de aceptación, Fase 1B: glorieta semaforizada y divergencias

Hecha el 2026-12-28 con HASIC 0.5.0 sobre `web/hasic.html`, abierta como archivo local, sin red, en Chromium sobre
Linux. No se probó en Windows. Se repite con `node tests/aceptacion_1b.js <carpeta>`. Datos completos en
[`resultados.json`](img/aceptacion_1b/resultados.json).

## Caso

[`glorieta_semaforizada.json`](../data/v2/glorieta_semaforizada.json), con volúmenes inventados:

- Isla central de 15 m de radio y dos carriles de 4 m en el anillo.
- Cuatro ramales (N, S, O, E), cada uno con dos carriles mixtos de entrada y dos de salida.
- En el Norte, un carril BRT que nace 30 m antes de la línea de detención. Sale por un carril BRT en el Sur.
- Cebras a 20 m del anillo, como recomienda el Manual 2024 en 6.1.3.8, con refugio.
- Una señal por acceso (`per_access`). El BRT tiene la suya.

## Conflictos

| Tipo | Puntos (pares de trayectorias) | Lugares distintos |
|---|---|---|
| X, cruce | 18 | 10 |
| M, convergencia | 39 | 8 |
| D, divergencia | 40 | 9 |

La misma glorieta sin BRT da 8 lugares de cada tipo. Con un carril en todo, 4 M y 4 D. Los dos casos están en las
pruebas automáticas.

| Divergencia pedida | Puntos |
|---|---|
| Salida que se separa del anillo, entre accesos distintos | 29 |
| Derecha que se desprende del directo | 4 |
| Separación de BRT y mixto en la aproximación Norte | 1 |

Las 6 restantes son entre movimientos del mismo acceso que se separan en el anillo.

## Plan

Ciclo de 135 s, 6 fases, saturación de 0,80 y demora media de 83 s por vehículo.

| Fase | Grupos | Verde (s) | Amarillo (s) | Todo rojo (s) |
|---|---|---|---|---|
| 1 | Norte: 1-5-9(1) | 19 | 3 | 1 |
| 2 | Este: 4-8-9(4) | 17 | 3 | 1 |
| 3 | Sur: 2-6-9(2) | 18 | 3 | 18 |
| 4 | Peatones: 21, 22, 23, 24 | 13 | 0 | 7 |
| 5 | Oeste: 3-7-9(3) | 15 | 3 | 1 |
| 6 | 1 BRT | 6 | 3 | 4 |

HASIC ordena los accesos en sentido horario, contrario a la circulación: así el que arranca llega al conflicto
cuando el anterior ya pasó, y casi todos los cambios quedan en 4 s. Los 18 s de la fase 3 son el tiempo que tarda el
último vehículo en recorrer el anillo y llegar a la cebra de salida más lejana.

Entretiempos, en segundos (la fila despeja y la columna entra):

| | 1-5-9(1) | 1 BRT | 2-6-9(2) | 3-7-9(3) | 4-8-9(4) | 21 | 22 | 23 | 24 |
|---|---|---|---|---|---|---|---|---|---|
| 1-5-9(1) | — | 4 | 11 | 8 | 4 | 4 | 17 | 13 | 21 |
| 1 BRT | 7 | — | 4 | 10 | 4 | 7 | 21 |  |  |
| 2-6-9(2) | 12 | 11 | — | 4 | 8 | 18 | 4 | 21 | 13 |
| 3-7-9(3) | 4 | 4 | 8 | — | 11 | 21 | 13 | 4 | 18 |
| 4-8-9(4) | 8 | 8 | 4 | 11 | — | 13 | 21 | 18 | 4 |
| 21 | 10 | 10 | 0 | 0 | 0 | — |  |  |  |
| 22 | 0 | 0 | 7 | 1 | 0 |  | — |  |  |
| 23 | 0 |  | 0 | 7 | 0 |  |  | — |  |
| 24 | 0 |  | 0 | 0 | 7 |  |  |  | — |

## Revisiones

| Revisión | Resultado |
|---|---|
| Elementos fuera del núcleo | Ninguno de los 130 puntos, ni las cebras. La D del carril BRT está antes de la línea de detención, sobre la calzada de su acceso: ahí es donde se separan |
| Guardar y recargar | Dibujo, JSON y cálculos idénticos |
| Radio de la isla central, con número y arrastrando | Cambia el JSON y el plan |
| Señal por carril | Ciclo de 125 s, 6 fases, saturación de 0,78 |
| Parcial, con el Oeste sin semáforo | Ciclo de 110 s, 5 fases, saturación de 0,78 |
| Matriz, PDF y Excel | Incluyen X, M y D, y los equivalentes RILSA |
| Solicitudes a internet y errores | Ninguno |
| Pruebas de las fases 1A, 1A.1 y 1A.2, y modo sencillo | Siguen pasando |

## Qué queda por mejorar en el caso

- El ciclo supera los 120 s que recomienda el Manual, y el nivel de servicio es F por la demora. Cada acceso necesita su
  fase, y el BRT y los peatones otra.
- El incumplimiento es la velocidad de despeje de 7 m/s en giros cerrados, ya acordada.
- El Norte entra por tres carriles a un anillo de dos. El BRT y la izquierda usan el interior, y por eso van en fases
  distintas.

## Capturas

| | |
|---|---|
| Glorieta | ![Glorieta](img/aceptacion_1b/01_glorieta.png) |
| X, M y D | ![Puntos](img/aceptacion_1b/02_anillo_de_cerca.png) |
| Tabla de conflictos | ![Conflictos](img/aceptacion_1b/03_conflictos.png) |
| Matriz | ![Matriz](img/aceptacion_1b/04_matriz.png) |
| Equivalentes RILSA | ![Equivalentes](img/aceptacion_1b/05_equivalentes_rilsa.png) |
| Fases | ![Fases](img/aceptacion_1b/06_fases.png) |
| Semaforización parcial | ![Parcial](img/aceptacion_1b/07_parcial.png) |
