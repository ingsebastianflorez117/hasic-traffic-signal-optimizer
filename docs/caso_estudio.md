# Caso de estudio

Archivo: [`data/interseccion_tipo.json`](../data/interseccion_tipo.json). **Los datos son
inventados** para mostrar la herramienta; no vienen de un aforo.

## La intersección

Una arteria norte-sur de tres carriles de entrada por sentido y separador de 3 m cruza una colectora
de dos carriles de entrada. Las izquierdas tienen carril propio. La hora pico tiene un 35 % de motos
y un FHP de 0,92.

El caso incluye dos incumplimientos a propósito: el acceso Oeste tiene una sola cara de semáforo, y
en el acceso Este la línea de detención está a 0,80 m de la cebra.

## Resultado

| | Plan existente | Plan recomendado |
|---|---|---|
| Fases | 4 | 4 |
| Ciclo (s) | 125 | 80 |
| Saturación crítica | 0,89 | 0,78 |
| Demora media (s/veh) | 50,5 | 38,4 |
| Nivel de servicio | D | D |
| Fallas de seguridad | 7 | 0 |

El plan existente opera con fases separadas para Oeste y Este. HASIC encuentra
7 fallas de seguridad en él, todas por entretiempos cortos:

- De 5 a 3-9(3) pasan 4 s y el entretiempo mínimo es 6 s.
- De 6 a 7 pasan 4 s y el entretiempo mínimo es 6 s.
- De 7 a 4-9(4) pasan 5 s y el entretiempo mínimo es 6 s.
- De 7 a 21 pasan 5 s y el entretiempo mínimo es 9 s.
- De 4-9(4) a 1-9(1) pasan 5 s y el entretiempo mínimo es 6 s.
- De 4-9(4) a 23 pasan 5 s y el entretiempo mínimo es 6 s.
- De 8 a 1-9(1) pasan 5 s y el entretiempo mínimo es 6 s.

![Fases del plan recomendado](img/fases.png)

## Segundo ejemplo

[`data/valencia_cra30_calle5.json`](../data/valencia_cra30_calle5.json) usa los volúmenes,
anchos, pendientes y velocidades del ejemplo A.4 de Valencia (2000). El libro concluye que la
intersección no cabe en un ciclo de 120 s (Y = 0,78 y ciclo óptimo de 206,8 s), y HASIC llega a la
misma conclusión (Y = 0,84, ciclo limitado a 120 s). Los valores no son iguales porque HASIC usa
entretiempos RILSA y otra saturación base. Las fórmulas sí se comparan con las cifras del libro en
`tests/test_formulas.py`.

## Repetir el cálculo

```bash
hasic calcular data/interseccion_tipo.json --pdf informe.pdf --excel informe.xlsx
```
