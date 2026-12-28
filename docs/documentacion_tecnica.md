# Documentación técnica

## 1. Estructura

| Módulo | Contenido |
|---|---|
| `core/modelo.py` | Datos de entrada, validación y JSON |
| `core/codificacion.py` | Códigos de movimientos |
| `core/geometria.py` | Carriles, cebras y trayectorias |
| `core/conflictos.py` | Puntos de conflicto, grupos y matriz |
| `core/entretiempos.py` | Amarillo y tiempos intermedios |
| `core/demanda.py` | Automóviles equivalentes, saturación y reparto por carril |
| `core/fases.py` | Búsqueda de fases, ciclo, verdes y verificación |
| `core/desempeno.py` | Capacidad, demora, nivel de servicio y cola |
| `core/normativa.py` | Diagnóstico, con umbrales en `core/normativa.json` |
| `core/motor.py` | `calcular(interseccion)` une todo lo anterior |
| `utils/`, `gui/` | Figuras, Excel, PDF y ventana |

El núcleo no depende de la interfaz:

```python
from hasic.core.modelo import Interseccion
from hasic.core.motor import calcular

resultado = calcular(Interseccion.abrir("data/interseccion_tipo.json"))
print(resultado.optimo.plan.ciclo)
```

## 2. Fuentes

- **RILSA**: FGSV, *Guidelines for Traffic Signals*. Los numerales citados son de esa versión.
- **Valencia**: Valencia Alaix, *Principios sobre semáforos*, Universidad Nacional de Colombia, 2000.
- **Chugchilán y García**: trabajo de titulación, Universidad Central del Ecuador, 2026. Aplica la
  misma fórmula de tiempo intermedio y la codificación `1-9(1)`.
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
| Cruce | Las líneas medias se cortan |
| Convergencia | Llegan a la misma salida. Se exceptúa la derecha con carril de salida propio |
| Proximidad | Izquierdas enfrentadas cuyas líneas medias pasan a menos de 2,3 m |
| Vehículo y peatón | La trayectoria corta una cebra |

Los movimientos que comparten carril forman un grupo. La matriz de grupos guarda el conflicto más
grave de sus movimientos:

- **P, permitido**: derecha con peatones de la cebra de salida; izquierda con esos peatones solo si
  avanza junto con el directo; izquierda con directo opuesto solo si es permisiva.
- **X, incompatible**: todo lo demás.

## 5. Entretiempos

RILSA 2.5:

```
tz = tü + tr − te        tr = (So + Lveh) / Vr        te = Se / Ve
```

| Quien despeja | tü | Vr | Lveh | Numeral |
|---|---|---|---|---|
| Directo | 3 s | 10 m/s | 6 m | 2.5.2, caso 1 |
| Giro | 2 s | 7 m/s; 5 m/s si R < 10 m | 6 m | 2.5.2, caso 2 |
| Peatón | 0 s | 1,2 m/s | 0 | 2.5.2, caso 6 |

- Entrada (2.5.3): vehículos a 40 km/h; peatones a 1,5 m/s, o te = 0 si el conflicto empieza a menos
  de 1 m del borde.
- Vehículo contra cebra: el punto está en el centro; si la cebra mide más de 4 m, 2 m antes de su final.
- Peatón: So va del inicio del cruce al final de la franja que ocupa el vehículo, en el sentido más
  desfavorable. Con refugio, se mide por tramo.
- Piso de RILSA: tü + tr ≥ amarillo + 1.
- Piso adicional: tz ≥ amarillo (criterio HASIC).
- Se toma el mayor valor entre todos los puntos del par y se redondea hacia arriba al segundo.

**Amarillo.** Por defecto, RILSA 2.4: 3 s hasta 50 km/h, 4 s hasta 60 y 5 s por encima. La opción de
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

- C se limita entre 30 y 120 s (RILSA 2.6) y se redondea hacia arriba a múltiplos de 5 s.
- Si una fase queda por debajo de su verde mínimo, se fija en él y se reparte el resto.
- Verde mínimo vehicular: 6 s por defecto. RILSA admite 5 s y Valencia indica de 6 a 10.
- Verde mínimo peatonal: 5 s y al menos la mitad del cruce (RILSA 2.7.4). Con refugio: el tramo más
  largo, el refugio y la mitad del otro.
- El peatón tarda más en despejar que el vehículo. Su verde termina antes, para no alargar el todo rojo.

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

## 10. Diagnóstico

Los umbrales, su fuente y si se contrastaron con el Manual 2024 están en `core/normativa.json`. La
Resolución 20253040037925 de 2025 publicó una fe de erratas del Manual.

## 11. Pruebas

- Se reproducen los valores publicados por Valencia (anexo A.4): ciclo de 206,8 s, reparto de verdes
  23-23-26-21, amarillos y saturación de giro.
- Se generan 60 intersecciones al azar y se comprueba cada plan segundo a segundo, con código
  independiente del que lo creó.

## 12. Límites

- Hasta cuatro accesos, con cualquier ángulo que deje 30° entre vecinos.
- Las bicicletas se cuentan dentro del flujo vehicular; no hay grupo semafórico ciclista.
- No modela transporte público con semáforo propio, coordinación entre intersecciones ni control
  accionado.
- El volumen peatonal se informa, pero no limita la capacidad de los giros.
- No adelanta el verde peatonal frente a los giros permitidos (RILSA 2.7.5).
- Los códigos 21 a 24 para peatones son una convención de esta herramienta.
