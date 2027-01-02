# Prueba de aceptación de la versión 0.7.0

Hecha el 2027-01-02 sobre `web/hasic.html`, abierta como archivo local y sin red. Se repite con
`node tests/aceptacion_1d.js <carpeta>`. Los tres casos son inventados.

| Paso | Resultado |
|---|---|
| Cruzar por mitades la cebra del Norte de [`cruce_brt_bici.json`](../data/v2/cruce_brt_bici.json) | Aparece el grupo 32 junto al 21, y el refugio |
| Agregar la cicloruta y darle semáforo propio | Aparece el grupo 43-44 (N). Al deshacer, se va |
| Canalizar la derecha del Oeste de [`cruce_carriles_separados.json`](../data/v2/cruce_carriles_separados.json) | Se dibuja la isla y aparece el cruce 293. Si cede el paso, se calcula por brechas |
| Separar 3 m el segundo carril del Sur | Calzada lateral con separador |
| Abrir [`avenida_por_mitades.json`](../data/v2/avenida_por_mitades.json), [`glorieta_cebras.json`](../data/v2/glorieta_cebras.json) y [`glorieta_avenida.json`](../data/v2/glorieta_avenida.json) | Se calculan y exportan a PDF y Excel |
| Cambiar [`glorieta_semaforizada.json`](../data/v2/glorieta_semaforizada.json) a semáforos en las cebras, y ponerle una avenida N-S | Aparecen los grupos de salida; los directos 1 y 2 pasan por el centro |

Sin errores de la página ni solicitudes de red.
