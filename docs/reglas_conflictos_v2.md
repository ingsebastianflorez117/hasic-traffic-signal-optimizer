# Cómo se generan los conflictos X, M y D desde el JSON

Se aplica al modo Intersección compleja. El código está en
[`core/geometria.py`](../src/hasic/core/geometria.py) y
[`core/conflictos.py`](../src/hasic/core/conflictos.py). Los puntos se recalculan en cada cambio; los
que trae el archivo en `conflicts` no se leen.

## 1. Del JSON a las trayectorias

1. Con `angle_deg`, los anchos de los carriles, la isla separadora, la cebra y la línea de detención se
   ubica cada carril de entrada y de salida.
2. Cada carril `in` produce una trayectoria por cada código de `movements`: recta si es directo, curva si
   gira. Va desde la línea de detención hasta un carril `out` del acceso de destino.
3. La corriente se identifica por el código y el tipo de carril: `1`, `1 BRT` y `41` (bicicleta) son tres
   corrientes distintas, con grupo semafórico propio. El usuario es `vehicle`, `brt` o `bici`.
4. BRT y bici salen por un carril de su mismo tipo. Si no hay, salen por los mixtos; la bicicleta
   conserva el lado del andén. Un vehículo mixto nunca sale por un carril BRT o bici.

### Núcleo

El núcleo es la calzada común: llega en cada acceso hasta la línea de detención, o hasta donde termina la curva
de la esquina si queda más lejos. En el dibujo es la línea discontinua que aparece con las trayectorias. Las
cebras, las líneas de detención y los puntos X y M quedan ahí o en su borde.

- El borde de un acceso está donde su calzada se separa de las vecinas. Con ángulos cerrados y vías anchas
  queda lejos del centro; si pasa de 25 m, el diagnóstico lo advierte.
- En esquinas de menos de 90° la curva no se alarga más que en una recta con el mismo radio.
- En esquinas de menos de 75° la cebra se corre lo necesario para llegar al andén que separa los accesos.
- Una isla no se puede poner ni arrastrar fuera del núcleo, las esquinas y los accesos. Si un archivo la
  trae afuera, el diagnóstico la marca como incumplimiento.

## 2. Qué pares se comparan

- Todas las corrientes de accesos distintos.
- En el mismo acceso, las de tipos distintos, por ejemplo la izquierda mixta con el BRT central, y las que
  salen de un mismo carril, que solo producen divergencias.
  Dos carriles del mismo tipo y acceso no suman puntos; si se cruzan entre sí, el diagnóstico marca
  «Asignación de carriles».

Se cuenta un punto por cada par de trayectorias, así que un movimiento con dos carriles aporta más puntos
que con uno.

## 3. X, cruce

Las líneas medias de las dos trayectorias se cortan. Cada corte es una X.

## 4. M, convergencia

Las dos corrientes van a la misma salida y además:

- terminan en el mismo carril `out`, o
- vienen de accesos distintos hacia carriles `out` del mismo tipo y ninguna es un giro a la derecha. Se
  cuenta porque el conductor puede tomar cualquiera de esos carriles.

La derecha con carril de salida propio queda libre. Cada par tiene como máximo una M, y después de unirse
en el mismo carril no se cuentan más cruces.

## 5. D, divergencia

Dos recorridos que iban juntos se separan. Hay tres casos:

| Caso | Dónde queda la D |
|---|---|
| Movimientos de un mismo carril, como la derecha que se desprende del directo | Donde sus líneas medias se alejan 0,30 m |
| Salida de una glorieta | Donde el que sale deja el carril del anillo y el otro sigue |
| Carril BRT, bici o de giro que nace en la aproximación (`length_m`) | Donde empieza a separarse del carril vecino, 10 m antes de tener su ancho completo |

La divergencia es compatible: los dos vehículos van uno detrás del otro, así que no exige fases separadas ni
entretiempo. En la matriz aparece como D si es lo único entre dos grupos, y en la diagonal si los movimientos de un
grupo se separan entre sí. La tercera queda antes de la línea de detención, sobre la calzada del acceso y fuera
del núcleo.

### Puntos y lugares

Se cuenta un punto por cada par de trayectorias. Varios pares coinciden en el mismo sitio, sobre todo en una
glorieta, por eso la tabla muestra también los **lugares**: puntos del mismo tipo a menos de 1,5 m.

## 6. Otros puntos

- **Proximidad**: izquierdas enfrentadas que no se cortan pero pasan a menos de 2,3 m. No se suma a X ni a M.
- **Peatón** (`ped`): cada trayectoria que atraviesa una cebra. Tiene su propia tabla.

## 7. Cómo entran al cálculo

Cada punto recibe un tratamiento. El más exigente de los puntos entre dos grupos define la matriz de
compatibilidad (I incompatible, P permitido), y de ella salen las fases.

| Punto | Tratamiento |
|---|---|
| X o M entre vehículos | Fases separadas, salvo la izquierda permisiva entre accesos enfrentados si el usuario la activa |
| Cualquier X o M con BRT | Fases separadas |
| D | Compatible, no exige nada |
| Derecha que cruza la bicicleta directa del mismo acceso | Cede el paso (Manual 2024, 6.2.5.4). Se puede desactivar en Parámetros |
| Bicicleta directa que sale por el carril mixto junto con el directo de su acceso | Cede el paso, con advertencia |
| Vehículo que gira y peatón de la calle de destino | Según los parámetros de giros con peatones |
| Otros de vehículo y peatón | Fases separadas |

El entretiempo se calcula en cada punto con las distancias medidas sobre sus trayectorias y la longitud y
velocidad del usuario. El ciclo y los verdes dependen de esos entretiempos y de los volúmenes.

## 8. Valores para BRT y bici

| Dato | Valor | Fuente |
|---|---|---|
| Longitud del bus BRT | 27 m | Criterio HASIC, biarticulado |
| Equivalencia del bus BRT | 4,5 ADE | Criterio HASIC: 27 m entre 6 m por automóvil en cola |
| Ancho recomendado del carril BRT | 3,25 m | Criterio HASIC |
| Saturación del carril bici | 2000 bici/h de verde | FHWA-RD-98-108 |
| Velocidad de entrada de la bicicleta | 5 m/s | RILSA 2.5.3 |

Los criterios HASIC deben calibrarse con mediciones locales. Todos se editan en Parámetros, menos el ancho
recomendado, que está en `core/normativa.json`.

## 9. Qué cambia cada edición

| Edición | Efecto en los conflictos |
|---|---|
| Ángulo de un acceso | Mueve todas sus trayectorias: aparecen, desaparecen o se desplazan puntos |
| Tipo de un carril | Cambia el usuario, el grupo, los pares que se comparan y el carril de salida |
| Agregar o quitar un carril o un movimiento | Agrega o quita trayectorias |
| Ancho de carril, isla separadora o retranqueo | Desplaza puntos y cambia los entretiempos |
| Agregar un acceso | Agrega sus trayectorias y los giros de los demás accesos hacia él |
| Isla o refugio | No agrega X ni M. Cambia los tiempos peatonales si divide una cebra, y el diagnóstico si invade un carril o una trayectoria |
| Abrir o ampliar un separador | Corre los carriles: desplaza puntos, distancias de despeje y longitud de la cebra |
| Línea de parada, o semáforo a lo largo de la vía | No cambia los pares; cambia las distancias de despeje y de entrada, y con ellas los entretiempos |
| Semáforo de lado | Nada en el cálculo; solo su ubicación |
| Volumen | No cambia los puntos; cambia el ciclo, los verdes y a veces las fases |

## 10. Glorieta

Se circula en sentido antihorario. Cada recorrido entra con una curva tangente al anillo, sigue por un solo carril y
sale con otra curva tangente. El carril exterior de entrada toma el carril exterior del anillo, y el siguiente
el interior; las salidas siguen la misma regla. Si el acceso tiene un solo carril mixto, la izquierda y el giro en
U van por el interior.

### Movimientos rotacionales y equivalentes RILSA

Los códigos no cambian: identifican de dónde viene y a dónde va cada movimiento.

| Movimiento rotacional | Ángulo entre los ejes de entrada y salida, con cuatro ramales | Equivalente | N | S | O | E |
|---|---|---|---|---|---|---|
| Primera salida | 90° | Derecha | `9(1)` | `9(2)` | `9(3)` | `9(4)` |
| Segunda salida | 180° | Directo | `1` | `2` | `3` | `4` |
| Tercera salida | 270° | Izquierda | `5` | `6` | `7` | `8` |
| Cuarta salida | 360° | Giro en U | `10(1)` | `10(2)` | `10(3)` | `10(4)` |

El arco que se recorre dentro del anillo es menor, porque los empalmes consumen parte del ángulo; la tabla de la
aplicación lo da para cada carril. La equivalencia es solo de origen y destino. Los conflictos no son los de un cruce: se calculan sobre el anillo.

### Conflictos

- **M**: un recorrido entra al carril del anillo por el que ya viene otro, o los dos toman el mismo carril de salida.
- **D**: uno sale y el otro sigue por el mismo carril.
- **X**: el que entra al carril interior, o sale de él, corta al que circula por el exterior.

Con dos carriles en el anillo y en cada ramal, cuatro ramales dan 8 lugares de cada tipo. Con uno, 4 M y 4 D.

### Semáforos y tiempos

| Modo | Grupos |
|---|---|
| `per_access` | Uno por acceso. BRT y bici conservan su propio semáforo, como en un cruce |
| `per_lane` | Uno por carril de entrada |
| `partial` | Uno por acceso semaforizado. Los demás ceden el paso (SR-02): no entran en las fases |
| `yield` | Ninguno. No hay ciclo, fases ni entretiempos |

Cabezas semafóricas de cada acceso, todas a la altura de la línea de parada, justo antes de la cebra:

| Cabeza | Lugar usual |
|---|---|
| Primera | Poste en el andén derecho |
| Segunda | Poste en el separador. Si mide menos de 0,60 m, en ménsula sobre el carril interior |
| Las demás | En ménsula, repartidas sobre los carriles mixtos |
| Una por cada carril BRT o bici | Sobre su carril |
| Peatonales | Una en cada extremo de la cebra |

El mínimo es de dos cabezas, y una más por cada carril mixto que pase de dos (Manual 2024, 4.5.3). Con `per_lane` va
una sobre cada carril. El Manual pone el poste a 3 m o más de la línea de parada (4.5.1); sobre la línea, como sale por
omisión, el diagnóstico lo advierte. El campo **De la línea al semáforo** lo corrige sin cambiar los entretiempos.

- Todos los movimientos despejan a la velocidad de giro, incluso el equivalente al directo.
- Un vehículo que sale solo puede coincidir con el peatón de esa cebra si la salida tiene un carril. RILSA 2.3.1.3
  pide señal propia cuando se gira por dos carriles.
- El Manual 2024, numeral 6.1.3.8 (págs. 528 y 529), recomienda la cebra a 20 m o más de la glorieta, y a 5 m o más en
  una miniglorieta. Es la distancia al crear una y se puede cambiar. Con menos, el diagnóstico lo advierte y dice
  cuántos vehículos caben entre la cebra y el anillo. El motivo del Manual es que el peatón no cruce donde se
  encuentran los vehículos.
- **Bloqueo del anillo por cola** es otra advertencia, una por acceso, y es un criterio de HASIC: el Manual no lo dice. Sale
  con la cebra a menos de 20 m, o de 5 m en una miniglorieta, y cuenta un vehículo por carril de salida cada 6 m.
- Al acercar la cebra, la línea de parada va con ella: bajan S0 y Se, y con ellos tr, te y el entretiempo. X, M y D no
  cambian de número, porque los recorridos por el anillo son los mismos. El amarillo tampoco: depende de la velocidad.
- La longitud del cruce peatonal cambia solo si la cebra entra en la curva del bordillo, donde la calzada se ensancha.
- El ciclo queda entre 60 y 200 s, como en un cruce. Solo pasa de 200 s si los verdes mínimos y los entretiempos no caben, y
  el diagnóstico lo dice.

### Medidas que se revisan

| Medida | Límite | Fuente |
|---|---|---|
| Diámetro de la isleta central | 25 m o más (radio de 12,5 m) | INVIAS 2008, tabla 6.5, pág. 185 |
| Diámetro del círculo inscrito | 50 m o más | La misma |
| Radio interior de entrada y de salida | 30 m y 40 m o más | La misma |
| Ancho de entrecruzamiento W | 15 m o menos | La misma |
| Relación W/L | De 0,25 a 0,40 | La misma |
| Demanda del tramo | Hasta `Qp = 160·W·(1 + e/W)/(1 + W/L)` | INVIAS 2008, pág. 183 |
| La misma, para diseño | Hasta el 85 % de Qp | UPTC 2021, pág. 35 |

En una glorieta convencional lo que no cumple es un incumplimiento. En una miniglorieta es una advertencia, y además se
revisan las recomendaciones de la UPTC (2021): círculo inscrito de 23 a 32 m, con 27 m o más para un camión C3; carril
del anillo de 3 a 4 m; carril de entrada o salida de 4 a 6,2 m; un carril en el anillo; hasta cuatro ramales, y vías de
40 km/h o menos.

- W es el ancho del anillo. L se mide por el eje del anillo entre los separadores de los dos accesos; con isletas
  direccionales más anchas, como las de la figura 6.14, L sería menor. `e` promedia el ancho de la entrada y el del anillo.
- La fórmula es para glorietas sin semáforos. Con ellos, una demanda mayor que Qp queda como advertencia.
- El INVIAS da además ángulos ideales de 60° a la entrada y 30° a la salida. HASIC no los revisa.
- Es un manual de carreteras. En ciudad, la autoridad local puede pedir otras medidas.

### Entradas que ceden el paso

La capacidad por carril es `c = A·e^(-B·vc)`, en ADE/h, con `vc` el flujo que circula frente a la entrada.

| Carriles de entrada / del anillo | A y B, NCHRP 672 y HCM 2010 | A y B, HCM 6 |
|---|---|---|
| 1 / 1 | 1130; 0,00100 | 1380; 0,00102 |
| 2 / 1 | 1130; 0,00100 | 1420; 0,00091 |
| 1 / 2 | 1130; 0,00070 | 1420; 0,00085 |
| 2 / 2, derecho | 1130; 0,00070 | 1420; 0,00085 |
| 2 / 2, izquierdo | 1130; 0,00075 | 1350; 0,00092 |

- Demora de control: `d = 3600/c + 900·T·[(x - 1) + √((x - 1)² + (3600/c)·x/(450·T))] + 5·mín(x; 1)`, con T = 0,25 h.
- Nivel de servicio: A hasta 10 s, B 15, C 25, D 35, E 50; F con más de 50 s o x mayor que 1.
- Los flujos se pasan a automóviles con la tabla 6.9 del INVIAS (pág. 193), columna de glorietas: bus y camión 2,8,
  motocicleta 0,75 y bicicleta 0,5. El bus BRT conserva la equivalencia de Parámetros, porque la tabla no lo trae.
- Con tres carriles se usan los valores de dos. No se descuenta el efecto de los peatones, ni que un semáforo vecino
  agrupe el flujo. Los coeficientes son de Estados Unidos y no están calibrados para Colombia.

### Bicicletas

| Tratamiento | Conflictos | Capacidad |
|---|---|---|
| En el tráfico (`mixed`) | X, M y D dentro del anillo, como cualquier vehículo | Cada una suma 0,5 ADE al flujo que circula |
| Senda aparte (`segregated`) | X con las entradas y salidas de los ramales que cruza; ninguna M ni D en el anillo | No suman al flujo que circula |

La senda va en el sentido del anillo y cruza cada ramal junto a la cebra, del lado del anillo. Allí la bicicleta espera como
el peatón, así que ese cruce no exige fase ni entretiempo propios; es un criterio de HASIC. Solo la usan las bicicletas que
entran por un carril bici. No se calcula la espera de la bicicleta en esos cruces, así que su demora queda corta. La guía de NACTO acepta la mezcla en glorietas pequeñas y calmadas y prefiere separarlas con
más de 6.000 vehículos al día; HASIC toma la hora pico como el 10 % del día.

### Semáforos solo en las cebras y avenida por el centro

Con `signal_mode: crosswalk` cada ramal tiene un grupo de entrada, uno de salida (`Salida N`) y las dos mitades de su
cebra. La salida es incompatible con la mitad 3n; la entrada, con la 2n. Las entradas no se excluyen entre sí, porque en
el anillo ceden el paso. La demora en el anillo y ante la cebra de la salida no está en el resultado.

Con `through_axis` los directos de la avenida van rectos por el centro y se cruzan (X) con las trayectorias del anillo.
Se calcula una sola línea de detención por acceso: no hay espera dentro de la isla.

## 11. Cebras por partes, canal y calzada lateral

Cada cebra se divide en los cruces que tienen semáforo propio: entrada, salida, canal de la derecha y cicloruta. Un
vehículo es incompatible solo con las partes que pisa su trayectoria. El verde mínimo, el despeje y el entretiempo de
cada parte usan su propia longitud.

- **Canal de la derecha.** Su giro cruza la parte 29n y no la 2n. Si cede el paso no tiene semáforo ni fase, y su
  capacidad sale de la fórmula de Siegloch con brecha crítica de 6,2 s y seguimiento de 3,3 s (HCM).
- **Canal de varios carriles.** Todos sus carriles cruzan el 29n. El cruce es perpendicular al canal, así que su largo es el
  ancho del canal. Los que siguen por la calzada no lo cruzan, y la cebra principal termina en la isla.
- **Cicloruta por el separador.** Las dos direcciones van juntas. Su plataforma es el refugio: cada mitad de la cebra se cruza
  aparte, y las bicicletas pasan entre las dos sin conflicto con ellas. Si termina en el acceso no tiene grupo.
- **Cicloruta junto al andén y figuras del dibujo.** No crean conflictos ni entretiempos.
- **Calzada lateral.** Un giro de la calzada central que corta un directo de la lateral con el mismo verde es un
  incumplimiento. HASIC no los separa solo: hay que pasar el giro a la calzada contigua.
- **Izquierda por acceso.** `left_turn` manda sobre el parámetro general en los conflictos de esa izquierda.

## 12. Límites

- Hasta 8 accesos; el máximo usual es 6 y se cambia en Parámetros. Los movimientos de las diagonales se
  nombran `origen>destino`, porque los códigos 1 a 10 solo definen N, S, O y E.
- Con más de cuatro accesos se permiten hasta 8 fases. Si hay muchas, se evalúa una parte de los órdenes
  posibles, no todos.
- En la glorieta nadie cambia de carril dentro del anillo, no hay carriles BRT propios en él y no se calcula la cola
  que puede formarse dentro.
- En una glorieta que una avenida atraviesa no hay líneas de espera dentro de la isla. No se puede dibujar una glorieta
  tangente a una avenida.
- Se interpreta una intersección. `connections` y `level` se guardan, pero no intervienen.
- La geometría de las trayectorias es de diseño, no la huella barrida de un bus articulado.
