# Prueba de aceptación de la versión 0.8.0

Hecha el 2027-01-02 sobre `web/hasic.html`, abierta como archivo local y sin red. Se repite con
`node tests/aceptacion_1e.js <carpeta>`. Parte de una intersección nueva.

| Paso | Resultado |
|---|---|
| Poner las dos ciclorutas junto al andén del Este | Se dibujan. La matriz de entretiempos queda igual |
| Poner la cicloruta por el separador en el Norte | Se dibuja y no crea grupos |
| Ponerla también en el Sur | Aparecen los grupos 41 y 42 |
| Cruzar el Norte por mitades | Aparece el grupo 32. La plataforma de la cicloruta es el refugio |
| Quitar la cicloruta del Sur | Se van los grupos y queda un separador del mismo ancho |
| Canalizar la derecha del Este y quitar el cruce del canal | Aparece el grupo 294 y luego se va. Al deshacer, vuelve |
| Correr el acceso Este 4 m | El acceso se corre. Al deshacer, vuelve a su lugar |

Sin errores de la página ni solicitudes de red. [`avenida_cicloruta_central.json`](../data/v2/avenida_cicloruta_central.json)
es un ejemplo inventado que reúne estos elementos.
