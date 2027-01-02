# Prueba de la guía de uso (0.10.1)

Hecha el 2027-01-02 sobre `web/hasic.html`, abierta como archivo local y sin red. Se repite con
`node tests/aceptacion_guia.js <carpeta>`.

- Arma desde cero los siete ejemplos de la [guía](guia_de_uso.md), con los botones, campos y menús que ella nombra, y los
  compara con `data/v2/guia_*.json`. Si un control cambia de nombre o de efecto, la prueba falla.
- Abre el panel, busca, salta a una sección, llega con **?** desde el elemento elegido y abre un ejemplo.
- `tests/test_guia.py` revisa que todo nombre en negrita exista en la interfaz y que los enlaces y figuras estén completos.

Con `GUIA_ESCRIBIR=1` vuelve a generar los ejemplos y las figuras. Después hay que correr `python web/construir.py`.
