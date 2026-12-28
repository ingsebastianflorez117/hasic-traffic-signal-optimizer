# Caso de estudio

Archivo: [`data/interseccion_tipo.json`](../data/interseccion_tipo.json). **Los datos son
inventados** para mostrar la herramienta; no vienen de un aforo.

## La intersección

Una arteria norte-sur de tres carriles de entrada por sentido y separador de 3 m cruza una colectora
de dos carriles de entrada. Las izquierdas tienen carril propio. La hora pico tiene un 35 % de motos
y un FHP de 0,92.

El caso incluye tres incumplimientos a propósito: el acceso Oeste tiene una sola cara de semáforo, en
el acceso Este la línea de detención está a 0,80 m de la cebra y la demarcación de no bloquear no
tiene la señal SR-47. El diagnóstico agrega un cuarto: los giros cerrados se despejan a 7 m/s y el
Manual fija 5 m/s.

## Resultado

| | Plan existente | Plan recomendado |
|---|---|---|
| Fases | 4 | 4 |
| Ciclo (s) | 125 | 70 |
| Saturación crítica | 0,89 | 0,76 |
| Demora media (s/veh) | 50,4 | 34,8 |
| Nivel de servicio | D | C |
| Fallas de seguridad | 3 | 0 |

El plan existente opera con fases separadas para Oeste y Este. HASIC encuentra
3 fallas de seguridad en él, todas por entretiempos cortos:

- De 7 a 21 pasan 5 s y el entretiempo mínimo es 8 s.
- De 4-9(4) a 1-9(1) pasan 5 s y el entretiempo mínimo es 8 s.
- De 4-9(4) a 23 pasan 5 s y el entretiempo mínimo es 10 s.

Las dos que terminan en 8 y 10 s las fijan las bicicletas, que despejan más despacio que los
automóviles.

![Fases del plan recomendado](img/fases.png)

## Segundo ejemplo

[`data/valencia_cra30_calle5.json`](../data/valencia_cra30_calle5.json) usa los volúmenes,
anchos, pendientes y velocidades del ejemplo A.4 de Valencia (2000). El libro concluye que la
intersección no cabe en un ciclo de 120 s (Y = 0,78 y ciclo óptimo de 206,8 s). HASIC llega a algo
parecido: Y = 0,83 y un ciclo limitado a 200 s, con saturación crítica de 0,93. Los valores no son iguales porque HASIC usa
entretiempos del Manual 2024 y otra saturación base. Las fórmulas sí se comparan con las cifras del libro en
`tests/test_formulas.py`.

## Repetir el cálculo

```bash
hasic calcular data/interseccion_tipo.json --pdf informe.pdf --excel informe.xlsx
```
