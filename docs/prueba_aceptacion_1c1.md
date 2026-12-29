# Prueba de aceptación, Fase 1C.1: distancia al anillo

Hecha el 2026-12-29 con HASIC 0.6.1 sobre `web/hasic.html`, abierta como archivo local y sin red. Se repite con
`node tests/aceptacion_1c1.js <carpeta>`. Datos completos en [`resultados.json`](img/aceptacion_1c1/resultados.json). También
corre en Microsoft Edge sobre Windows, en GitHub Actions, con cada cambio del repositorio.

## Qué fallaba en la 0.6.0

El cálculo sí respondía a la distancia de la cebra. Lo que faltaba era poder mover el conjunto:

- Los campos de la línea de parada y de los semáforos medían desde la cebra o desde la línea, no desde el anillo. Un 5 allí
  movía la línea menos de 4 m o corría solo el poste, y el ciclo no cambiaba.
- Al arrastrar la línea hacia el anillo, se detenía en la cebra. El control de la cebra no pasaba de 15 m.
- La advertencia de la cebra cambiaba de resultado, pero no se veía en el resumen ni en **Último cambio**.
- En archivos sin los radios del INVIAS, una cebra muy cercana quedaba más lejos de lo que decía el JSON, donde termina la
  curva de la esquina.

## Caso A, 20 m, y caso B, 5 m

Glorieta semaforizada por acceso, de cuatro accesos y dos carriles por sentido
([en el tráfico](../tests/datos/glorieta_1c1.json) y [con senda](../tests/datos/glorieta_1c1_senda.json)). La distancia va del anillo a
la cebra. La línea de parada y los semáforos quedan 3,2 m más atrás: a 23,2 y 8,2 m.

| | Tráfico, A | Tráfico, B | Senda, A | Senda, B |
|---|---|---|---|---|
| X / M / D | 16 / 32 / 32 | 16 / 32 / 32 | 112 / 32 / 32 | 112 / 32 / 32 |
| Entretiempo mayor (s) | 33 | 26 | 21 | 17 |
| Amarillo por fase (s) | 3 | 3 | 3 | 3 |
| Todo rojo, suma de las fases (s) | 40 | 33 | 29 | 25 |
| Tiempo perdido (s) | 52 | 45 | 41 | 37 |
| Fases | 5 | 5 | 5 | 5 |
| Ciclo (s) | 140 | 125 | 110 | 100 |
| Saturación | 0,75 | 0,75 | 0,77 | 0,79 |
| Demora (s/veh) | 78 | 71 | 58 | 56 |
| Nivel | E | E | E | E |
| Incumplimientos | 10 | 10 | 10 | 10 |
| Advertencias | 3 | 11 | 6 | 14 |

La quinta fase es peatonal y no lleva amarillo.

| A 20 m | A 5 m |
|---|---|
| ![A 20 m](img/aceptacion_1c1/trafico_a_20_m.png) | ![A 5 m](img/aceptacion_1c1/trafico_a_5_m.png) |

Un entretiempo de ejemplo, el de la bicicleta que sale por el directo del Norte y el peatón que cruza el ramal de salida:

| Distancia | S0 (m) | tr (s) | Se (m) | te (s) | tz (s) | Adoptado (s) |
|---|---|---|---|---|---|---|
| 20 m | 100,23 | 25,06 | 0 | 0 | 26,06 | 27 |
| 5 m | 70,23 | 17,56 | 0 | 0 | 18,56 | 19 |

S0 baja 30 m porque se acercan la línea de salida y la cebra de llegada, 15 m cada una.

## Qué no cambia, y por qué

- **X, M y D:** los recorridos por el anillo son los mismos. Los puntos están dentro de él y la línea de parada, fuera.
- **Amarillo:** depende de la velocidad del acceso.
- **Fases:** los movimientos que se cruzan son los mismos.
- **Algunos entretiempos entre vehículos:** S0 y Se bajan 15 m cada uno. Si las dos velocidades son de 7 m/s, tr y te bajan lo
  mismo y tz queda igual.
- **Cruce peatonal:** en este caso mide 15,2 m en A y en B, porque la cebra sigue fuera de la curva del bordillo. Con los radios
  del INVIAS sí entra en ella: el cruce pasa de 15,2 a 19,7 m, el verde mínimo de 10 a 13 s y el despeje de 7 a 9 s.

El ciclo y la demora bajan al acercar la cebra porque hay menos que despejar. El cálculo no descuenta el bloqueo del anillo,
y por eso lo advierte. Una demora menor a 5 m no significa que esa ubicación sea mejor.

## Diagnóstico

Los incumplimientos son los mismos 10 en A y en B. Nueve son de geometría y ninguno depende de la cebra:

1. Círculo inscrito de 46 m; el mínimo es 50 m.
2. a 5. Radio de entrada de 12 m en los cuatro accesos; el mínimo es 30 m.
6. a 9. Radio de salida de 12 m en los cuatro accesos; el mínimo es 40 m.
10. Velocidad de despeje de 7 m/s en giros cerrados; el máximo del Manual es 5 m/s. Es un parámetro elegido.

Al pasar de A a B aparecen ocho advertencias, dos por acceso, y no desaparece ninguna. Al volver a 20 m se van las ocho:

- **Cebra en la glorieta:** a menos de los 20 m que recomienda el Manual 2024 (6.1.3.8).
- **Bloqueo del anillo por cola:** criterio de HASIC. El Manual no lo dice.

![Diagnóstico](img/aceptacion_1c1/trafico_diagnostico.png)

## Otras comprobaciones

- Escribir el número, arrastrar la línea o usar **Igualar en todos los accesos** da el mismo JSON y los mismos resultados.
- Al guardar a 5 m y volver a abrir, los resultados son los mismos. Deshacer devuelve los de 20 m.
- El ciclo queda entre 60 y 200 s: en este caso, sin demanda da 75 (lo que piden los verdes mínimos y los entretiempos) y con el triple de demanda da 200.
- Las pruebas de las fases 1A a 1C siguen pasando, y la intersección sencilla da los mismos resultados que en la 0.5.0.
