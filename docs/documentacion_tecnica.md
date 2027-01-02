# Documentación técnica

## 1. Estructura

| Módulo | Contenido |
|---|---|
| `core/modelo.py` | Datos de entrada, validación y JSON |
| `core/esquema.py` | JSON 2.0 del editor geométrico ([esquema](esquema_json_v2.md)) y su conversión al modelo |
| `core/codificacion.py` | Códigos de movimientos |
| `core/geometria.py` | Carriles, cebras y trayectorias |
| `core/glorieta.py` | Anillo, empalmes y capacidad de las entradas sin semáforo |
| `core/conflictos.py` | Puntos de conflicto, grupos y matriz |
| `core/entretiempos.py` | Amarillo y tiempos intermedios |
| `core/ingenieria.py` | Fórmulas complementarias de Ingeniería de Tránsito (sección 15) |
| `core/demanda.py` | Automóviles equivalentes, saturación y reparto por carril |
| `core/fases.py` | Búsqueda de fases, ciclo, verdes y verificación |
| `core/desempeno.py` | Capacidad, demora, nivel de servicio y cola |
| `core/normativa.py` | Diagnóstico, con umbrales en `core/normativa.json` |
| `core/motor.py` | `calcular(interseccion)` une todo lo anterior |
| `utils/`, `gui/` | Figuras, Excel, informe y planeamiento en PDF, `.sig` de Vissim y ventana |
| `web/` | Sesión, dibujo y tablas para la versión del navegador (sección 14) |

El núcleo no depende de la interfaz:

```python
from hasic.core.modelo import Interseccion
from hasic.core.motor import calcular

resultado = calcular(Interseccion.abrir("data/interseccion_tipo.json"))
print(resultado.optimo.plan.ciclo)
```

## 2. Fuentes

- **Manual**: Manual de Señalización Vial de Colombia, ANSV, segunda edición, 2024.
- **RILSA**: FGSV, *Guidelines for Traffic Signals*. Los numerales citados son de esa versión.
- **Valencia**: Valencia Alaix, *Principios sobre semáforos*, Universidad Nacional de Colombia, 2000.
- **Chugchilán y García**: trabajo de titulación, Universidad Central del Ecuador, 2026. Aplica la
  misma fórmula de tiempo intermedio y la codificación `1-9(1)`.
- **Ingeniería de Tránsito**: Cal y Mayor y Cárdenas, *Ingeniería de Tránsito. Fundamentos y aplicaciones*, 9.ª
  edición, Alfaomega, 2018. Complementa las anteriores; no las reemplaza.
- **HCM 2000**: demora y niveles de servicio.
- **Criterio HASIC**: decisión propia de esta herramienta; se señala cada vez.

## 3. Trayectorias

Cada trayectoria va por la línea media del carril, desde la línea de detención hasta la salida
(RILSA 2.5.1).

- Directo: recta entre los bordes de la intersección.
- Derecha: curva tangente que acompaña el radio de la esquina.
- Izquierda: cuarto de elipse que empieza en la mitad de la cebra (criterio HASIC).
- Giro en U: semicírculo hacia el primer carril de salida.

El radio interior de un giro es el radio mínimo de la curva menos medio carril.

## 4. Conflictos

Se comparan todas las trayectorias de accesos distintos y se registran cuatro tipos de punto:

| Tipo | Criterio |
|---|---|
| Cruce | Las líneas medias se cortan, o una llega justo a tocar la otra |
| Convergencia | Llegan a la misma salida. Se exceptúa la derecha con carril de salida propio |
| Proximidad | Izquierdas enfrentadas cuyas líneas medias pasan a menos de 2,3 m |
| Vehículo y peatón | La trayectoria corta una cebra |

Los movimientos que comparten carril forman un grupo. La matriz de grupos guarda el conflicto más
grave de sus movimientos:

- **P, permitido**: derecha con peatones de la cebra de salida; izquierda con esos peatones solo si
  avanza junto con el directo; izquierda con directo opuesto solo si es permisiva.
- **X, incompatible**: todo lo demás.

## 5. Entretiempos

El Manual (4.4.4) los llama tiempos de seguridad y usa la misma fórmula de RILSA 2.5:

```
Manual:  Ti = Tp + (Dd + Lv) / Vd − De / Ve
RILSA:   tz = tü + tr − te        tr = (So + Lveh) / Vr        te = Se / Ve
```

| Quien despeja | tü | Vr | Lveh | Fuente |
|---|---|---|---|---|
| Directo | 3 s | 10 m/s | 6 m | Manual 4.4.4 (admite 2 o 3 s); RILSA 2.5.2 |
| Giro | 2 s | 7 m/s | 6 m | Manual 4.4.4; RILSA 2.5.2 |
| Bicicleta | 1 s | 4 m/s | 0 | Manual 4.4.4 |
| Peatón | 1 s | 1,2 m/s | 0 | Manual 4.4.4 |

**Giros con radio menor a 10 m.** El Manual y RILSA fijan 5 m/s. Por decisión del autor del proyecto,
HASIC usa 7 m/s también en ellos, lo que acorta el entretiempo, y el diagnóstico lo informa como
incumplimiento. Para seguir el Manual, ponga 5 m/s en **Despeje, giros cerrados**.

La longitud de 6 m es de RILSA; el Manual pide la media de cada clase de vehículo.

- Entrada de vehículos: 7 m/s (Manual 4.4.4). RILSA 2.5.3 usa 40 km/h, que da entretiempos más
  largos. Conviene ese valor si los vehículos llegan rodando al cambio a verde.
- Entrada de peatones: te = 0, como permite el Manual.
- Bicicletas: se calculan aparte en los movimientos que tienen volumen de bicicletas, porque el
  Manual pide tratar cada grupo de usuarios como un flujo separado. No se calcula su entrada.
- Vehículo contra cebra: el punto está en el centro; si la cebra mide más de 4 m, 2 m antes de su final.
- Peatón: So es el ancho completo de la calzada o, con refugio, el del tramo donde está el conflicto.
- Piso: tz ≥ amarillo + 1 s cuando despeja un vehículo. El Manual define el tiempo de seguridad
  como el amarillo más un todo rojo; que ese todo rojo sea de 1 s o más es criterio HASIC. Cubre el
  piso de RILSA, tü + tr ≥ amarillo + 1.
- Se toma el mayor valor entre todos los puntos del par y se redondea hacia arriba al segundo.

El Manual advierte que pendientes fuertes, velocidades altas o muchos vehículos pesados requieren un
tiempo mayor. HASIC no lo aumenta solo: ajuste los parámetros.

**Amarillo.** Por defecto, 3 s hasta 50 km/h (Manual, figura 4-9, y RILSA 2.4), 4 s hasta 60 y 5 s por
encima (RILSA 2.4). La opción de
reacción y frenado usa Valencia 5.5.4.1, `AM = TR + v / (2d + 2gi)`, redondeado hacia arriba y
limitado entre 3 y 5 s.

**Todo rojo** de una fase = entretiempo del cambio de fase − amarillo.

## 6. Demanda y saturación

```
q = Σ(V · E) / FHP
s = s0 · f_sitio · (1 − 0,03 · i) / (1 + 1,53 · Σ(p / r))
y = q / s
```

- Equivalencias E (Valencia, tabla A.2): liviano 1; bus 2,25; camión 2,5; moto 0,33; bicicleta 0,2.
  La tabla A.3 trae valores medidos en Medellín: bus 1,56 y moto 0,82.
- s0 = 1650 ADE por hora de verde y carril, medido en Medellín por Cañas y Carmona (1993), según
  Valencia.
- Con p = 1 queda la expresión de Webster para un carril exclusivo de giro. Aplicarla en proporción a
  un carril compartido es criterio HASIC.
- La izquierda que cede ante el directo opuesto se multiplica por 1,75 (Valencia A.1.4).

El flujo se reparte entre los carriles posibles igualando y. La carga de un grupo es la de su carril
más cargado.

## 7. Fases y secuencia

1. Se hallan todos los conjuntos máximos de grupos compatibles (algoritmo de Bron-Kerbosch).
2. Se generan las combinaciones, sin fases sobrantes, que dan verde a todos los grupos.
3. De las 150 combinaciones más prometedoras se prueban todos los órdenes.
4. Cada grupo recibe un solo verde por ciclo, que puede abarcar varias fases seguidas.
5. Se programan los tiempos, se verifica la seguridad y se ordena por demora media.

El límite de 150 hace que la búsqueda sea aproximada en intersecciones con muchos grupos.

## 8. Ciclo y verdes

```
Webster:  C = (1,5 L + 5) / (1 − Y)
RILSA:    C = (L + Σ verdes mínimos fijos) / (1 − Σ y/x)
L = Σ entretiempos + n · (pérdida al arranque − ganancia en amarillo)
g = (y / Y) · (C − L)
```

- C varía con la demanda entre 60 y 200 s y se redondea hacia arriba a múltiplos de 5 s. El mínimo es
  el del Manual (4.8.6). El tope de 200 s es una decisión del autor del proyecto, porque en Bogotá
  operan ciclos de 135 s y más. Ambos se cambian en los parámetros.
- Si una fase queda por debajo de su verde mínimo, se fija en él y se reparte el resto.
- Verde mínimo vehicular: 6 s por defecto. RILSA admite 5 s y Valencia indica de 6 a 10.
- Verde mínimo peatonal: 7 s (Manual 4.6.8.4) y al menos la mitad del cruce (RILSA 2.7.4). Con refugio: el tramo más
  largo, el refugio y la mitad del otro.
- El peatón tarda más en despejar que el vehículo. Su verde termina antes, para no alargar el todo rojo.
- Los últimos 2 s del verde peatonal se muestran intermitentes, el máximo del Manual (4.6.5). El
  despeje transcurre en rojo.

Después se verifica cada par de grupos sobre la línea de tiempo: sin verdes simultáneos
incompatibles y con el entretiempo completo.

## 9. Desempeño

Demora del HCM 2000 con periodo de 15 minutos y llegadas aleatorias:

```
d = 0,5 C (1 − λ)² / (1 − mín(1, x) λ) + 900 T [(x − 1) + √((x − 1)² + 4x / (cT))]
```

Niveles: A ≤ 10, B ≤ 20, C ≤ 35, D ≤ 55, E ≤ 80 s; F por encima o con x > 1. La cola es la que se
acumula durante el rojo, a 6 m por automóvil equivalente, más el excedente si x > 1. Es un promedio,
no un percentil 95.

La demora de la intersección es el promedio ponderado por el flujo de cada carril, `Σ(q·d) / Σq`. El nivel sale de esa
demora, no de la saturación. Por eso puede haber nivel F con x = 0,80: la demanda cabe, pero con un ciclo largo y
muchas fases el primer término, la espera por el rojo, ya es alto. **Desempeño** da los dos términos (d1 y d2) por
carril y el aporte de cada fase y movimiento.

## 10. Diagnóstico

Los umbrales y su fuente están en `core/normativa.json`. Estos son los del Manual 2024:

| Tema | Requisito | Numeral |
|---|---|---|
| Caras vehiculares | 2, y una más por cada carril que pase de dos | 4.5.3 |
| Caras peatonales | 2 enfrentadas por cruce | 4.5.3, 4.6.4 |
| Poste del semáforo | A 3 m o más de la línea de detención | 4.5.1 |
| Línea de detención | 0,40 a 0,60 m de ancho; 0,50 m o más si la velocidad supera 50 km/h | 3.15.1.1, 3.18.3 |
| Línea de detención a cebra | 1,20 m o más | 3.18.3 |
| Línea de detención a borde de la vía que cruza | 7 a 12 m; nunca más de 15 m | 4.5.3 |
| Ancho de cebra | 2 m, más 0,5 m por cada 250 peatones/h por encima de 500, hasta 10 m | 3.18.5.1, tabla 6-2 |
| Refugio peatonal | 1,80 m o más | 4.5.3, 4.6.8.4 |
| Señal SP-23 | Necesaria si no se ven dos semáforos desde 80 m (200 m a más de 60 km/h) | 2.3.8 |
| Ubicación de la SP-23 | Según la velocidad, de 30 a 170 m | Tabla 2.11b |
| No bloquear intersección | La demarcación va siempre con la señal SR-47 | 3.18.4 |
| Izquierda en doble sentido | Solo con flecha verde | 4.4.1 |
| Giros con peatones | La fase combinada se describe para la derecha | 4.6.8.1 |
| Verde peatonal | 7 s o más | 4.6.8.4 |
| Ciclo | 60 a 120 s; más de 150 s requiere análisis y validación de la Autoridad de Tránsito | 4.8.6 |

Notas de interpretación:

- El Manual pide el volumen peatonal como promedio de las cuatro horas de mayor demanda. HASIC usa el
  volumen que se ingrese.
- La distancia de 7 a 12 m se mide desde la línea hasta el borde de la calzada que se cruza. Es la
  lectura de HASIC de «borde exterior del andén perpendicular al acceso». Por debajo de 7 m se
  informa como advertencia.
- La Resolución 20253040037925 de 2025 publicó una fe de erratas del Manual. Según su texto corrige
  errores tipográficos y pictográficos sin cambiar el contenido. Su anexo no se revisó.
- No se evalúan las condiciones que justifican instalar un semáforo (4.3.3), ni la altura de los
  postes (4.5.1 y 4.5.2).

## 11. Pruebas

- Se reproducen los valores publicados por Valencia (anexo A.4): ciclo de 206,8 s, reparto de verdes
  23-23-26-21, amarillos y saturación de giro.
- Se generan 60 intersecciones al azar y se comprueba cada plan segundo a segundo, con código
  independiente del que lo creó.
- `tests/test_complejo.py` cubre el JSON 2.0, las reglas de X y M y el editor. `tests/aceptacion_1a.js`,
  `aceptacion_1a1.js`, `aceptacion_1a2.js`, `aceptacion_1b.js`, `aceptacion_1b1.js`, `aceptacion_1c.js` y `aceptacion_1c1.js` hacen en el navegador las pruebas de aceptación
  [1A](prueba_aceptacion_1a.md), [1A.1](prueba_aceptacion_1a1.md), [1A.2](prueba_aceptacion_1a2.md), [1B](prueba_aceptacion_1b.md),
  [1B.1](prueba_aceptacion_1b1.md), [1C](prueba_aceptacion_1c.md) [1C.1](prueba_aceptacion_1c1.md), [0.7.0](prueba_aceptacion_1d.md) y [0.8.0](prueba_aceptacion_1e.md). Las seis últimas, con la [0.9.0](prueba_aceptacion_1f.md), corren también en Windows, con Edge y sin red, en cada cambio del repositorio.

- `tests/test_vissim.py` lee de vuelta cada `.sig` y comprueba sus verdes y entretiempos, con los ejemplos del
  repositorio. La [prueba 0.9.0](prueba_aceptacion_1f.md) hace el recorrido en el navegador.

## 12. Límites

- El `.sig` sigue la estructura que escribe Vissim 2020 (`version="202001"`), deducida de archivos reales. Un
  archivo completado se abrió en Vissim sin errores. No lleva etapas, interetapas ni listas de programas diarios. Un grupo con verde
  continuo queda con 1 s de rojo por ciclo, porque la secuencia necesita pasar por el rojo.
- Las glorietas tienen sus propias reglas, fuentes y límites en [Reglas de los conflictos](reglas_conflictos_v2.md#10-glorieta).
- Hasta cuatro accesos en la intersección sencilla y 8 en la compleja (6 si no se cambia el máximo), con
  30° o más entre vecinos.
- En la intersección sencilla las bicicletas se cuentan dentro del flujo vehicular y se verifica su
  despeje, sin grupo semafórico propio. Los carriles BRT y bici con señal propia están en la
  intersección compleja ([reglas](reglas_conflictos_v2.md)).
- La intersección compleja no evalúa un plan existente y solo está en la versión web.
- No modela prioridad del transporte público, desfases entre intersecciones ni control
  accionado.
- El ancho de carril y el volumen peatonal solo cambian la capacidad con la saturación ajustada (sección 15).
- No adelanta el verde peatonal frente a los giros permitidos (RILSA 2.7.5).
- Los códigos peatonales 21 a 24 y 31 a 34 y el 4 antepuesto de las bicicletas siguen la figura 4-7 del Manual de
  Planeación y Diseño (STT Bogotá, 2005); 29n es el uso de los planeamientos de la ciudad. Los de las diagonales (25 a 28,
  35 a 38 y `origen>destino`) son convenciones de esta herramienta.

## 13. Archivo .sig

`utils/vissim.py` escribe milisegundos. `display="3"` marca el inicio del verde y `display="1"` el del rojo; el
amarillo o el intermitente terminan en el inicio del rojo. El verde peatonal de HASIC ya incluye el
intermitente. El entretiempo de Vissim va del fin del verde de quien despeja al inicio del verde de quien
entra, la misma definición de RILSA, así que los valores pasan sin conversión.

## 14. Versión web

La página de `web/` corre este mismo código Python dentro del navegador con
[Pyodide](https://pyodide.org). No hay un servidor de cálculo ni fórmulas en JavaScript: los datos
no salen del navegador. Después de cargar, la página no pide nada a otros sitios.

| Archivo | Contenido |
|---|---|
| `src/hasic/web/sesion.py` | Documento abierto, historial, cálculo y exportación, como JSON |
| `src/hasic/web/sesion_compleja.py` | Lo mismo para el editor geométrico, sobre el JSON 2.0 |
| `src/hasic/web/escena.py` | El dibujo como lista de formas |
| `src/hasic/web/tabla.py` | Sustituto mínimo de `pandas.DataFrame`, para no descargar pandas |
| `web/trabajador.js` | Carga Python en un hilo aparte y atiende los pedidos de la página |
| `web/app.js`, `app.css`, `index.html` | Interfaz |
| `web/editor/` | Paneles, dibujo y menús del editor geométrico |
| `web/guia.js`, `web/guia.py` | Panel de la guía. Su texto es `docs/guia_de_uso.md`, que `construir.py` convierte a HTML |
| `web/v1/` | Respaldo de la versión 0.3.0 |
| `web/construir.py` | Arma `web/dist`, para cualquier sitio estático, y `web/hasic.html` |
| `web/arranque.js`, `web/local.js` | Solo en `hasic.html`: leen lo que en `web/dist` son archivos |
| `web/hasic.html` | La aplicación en un solo archivo. Se genera; no se edita a mano |

```bash
python web/construir.py                  # la primera vez descarga unos 350 MB
python -m http.server -d web/dist 8000   # http://localhost:8000
```

Los archivos `.json` son los mismos de la versión de escritorio. `tests/test_web.py` comprueba que
las tablas de la web son iguales a las que se obtienen con pandas.

## 15. Complementos de Ingeniería de Tránsito

Las páginas son las impresas del libro citado en la sección 2. Las fórmulas están en `core/ingenieria.py` y las pruebas,
con los ejemplos resueltos 11.1, 12.9 y 13.1 a 13.4, en `tests/test_ingenieria.py`.

### Saturación ajustada

Se activa con `metodo_capacidad = "ajustada"`. Por omisión sigue la de la sección 6.

```
s = s0 · f_sitio · f_ancho · f_pendiente · f_estacionamiento · f_buses · f_giros
f_giros = 1 / (1 + Σ p · (E − 1))
```

| Factor | Valor | Página |
|---|---|---|
| Ancho | 0,96 con menos de 3,05 m; 1,04 con más de 3,93 m | 465; valores del HCM, cuadro 18-13 |
| Pendiente | 1 − i/200, de −6 a 10 % | 465 |
| Estacionamiento | (N − 0,1 − 18·Nm/3600)/N | 466 |
| Buses que paran | (N − 14,4·Nb/3600)/N | 466 |
| Vuelta a la izquierda | E de la tabla 13.4, según flujo y carriles opuestos; 1,05 protegida | 513 |
| Vuelta a la derecha | E de la tabla 13.5, según los peatones | 513 |

Criterios de HASIC al aplicarla:

- El libro tiene dos procedimientos: factores sobre la saturación (capítulo 12) y equivalentes sobre el flujo (capítulo 13).
  Se combinan porque coinciden: 1/1,05 es el factor 0,95 de la izquierda y 1/1,18 el 0,85 de la derecha. Los equivalentes se
  pasan a la saturación, lo que da el mismo q/s y deja el flujo sin inflar.
- Se calcula carril por carril. El estacionamiento y los buses van, con N = 1, en el último carril mixto fuera del canal. La suma
  es la misma del grupo completo. El factor de utilización de carriles no se usa: HASIC ya reparte el flujo.
- El flujo opuesto es el de los directos de enfrente, sin dividir por el FHP, como en el ejemplo 13.2. Las motos y bicicletas,
  que el libro no trata, cuentan por su equivalencia.
- Los peatones son los de la cebra que la derecha cruza cediendo el paso. Con fase peatonal exclusiva rige el valor sin peatones.
- El giro en U se trata como una izquierda.
- En una glorieta semaforizada se conserva la reducción por radio. Las entradas que ceden y los carriles bici no cambian.
- El efecto de los peatones en la izquierda no se calcula: el libro remite al capítulo 31 del HCM 2010.

### Demora

`d = d1·PF + d2 + d3` (págs. 470 a 473). Con los valores iniciales PF = 1, I = 1 y d3 = 0, que es la demora de la sección 9.

- PF sale del tipo de llegada, de 1 a 6.
- I, dentro de d2, sale de la saturación de la intersección anterior.
- d3 sale de la cola inicial. También se suma a la cola.

### En qué difiere el libro de HASIC

| Tema | Ingeniería de Tránsito | HASIC | Qué se hizo |
|---|---|---|---|
| Entretiempo | Cruzar todo el ancho a la velocidad de llegada, sin restar la entrada (pág. 510) | Manual 4.4.4 y RILSA, hasta cada punto de conflicto | Se conserva la norma; **Contraste** muestra la diferencia |
| Amarillo | t + v/2a, con a = 3,05 m/s² | 3, 4 o 5 s por velocidad. La opción de reacción y frenado usa la misma fórmula, con a = 2,5 m/s² | Sin cambio |
| Pendiente | 0,5 % por cada 1 % | 3 % por cada 1 % (Webster) | Según el método |
| Izquierda que cede | 1,1 a 15, según el flujo opuesto | 1,75 fijo | Según el método |
| Buses y camiones | 1,5 cada uno; cita 2,0 del HCM y de México | 2,25 y 2,5 | Sin cambio: se editan en Parámetros |
| Motos | No las trata | 0,33 | Sin cambio |
| Saturación base | 1.800 a 1.900 | 1.650, medida en Medellín | Sin cambio |
| Ciclo mínimo | No fija; el ejemplo 13.4 usa 30 s | 60 s (Manual 4.8.6) | Sin cambio |
| Ciclo óptimo, reparto de verdes, d1, d2 y niveles de servicio | Las mismas fórmulas | Las mismas | Sirven de comprobación |

No se agregaron los sistemas coordinados (págs. 533 a 537), que son de varias intersecciones, ni el control accionado (págs. 537 a
543), que el libro describe sin un cálculo.
