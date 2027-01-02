# Prueba de aceptación de la versión 0.9.0

Hecha el 2027-01-02 sobre `web/hasic.html`, abierta como archivo local y sin red. Se repite con
`node tests/aceptacion_1f.js <carpeta>`. Parte del ejemplo de cebras por mitades.

| Paso | Resultado |
|---|---|
| Pulsar **Vissim .sig** | Baja un archivo con un programa por alternativa y una matriz de entretiempos |
| Abrir en la pestaña **Vissim** un `.sig` sin matriz y con una entrada adelantada | Lista los tiempos que no alcanzan y el emparejamiento de los grupos |
| **Guardar .sig completado** | Conserva los programas, agrega la matriz y el plan elegido |
| Abrir un archivo que no es `.sig` | Se rechaza y sigue abierto el anterior |
| **Quitar** | Desaparece la revisión |
| Pasar a la intersección sencilla y exportar | Baja su `.sig` |

Sin errores de la página ni solicitudes de red. **Falta abrir los archivos en Vissim**: aquí solo se comprobó que
su estructura es la de archivos reales de Vissim 2020 y que los verdes y entretiempos leídos de vuelta son los calculados.
