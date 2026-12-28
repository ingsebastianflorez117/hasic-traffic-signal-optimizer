'use strict';
// Último guion de la página: arranca en el modo que se usó por última vez.
if (recordado('hasic.modo') === 'complejo') modo = 'complejo';
prepararModo();
pedir('iniciar', modo, recordado(MODOS[modo].clave)).then(async r => {
  ejemplos = r.ejemplos;
  recibir(JSON.parse(r.estado));
  await calcular();
  $('carga').hidden = true;
  pedir('preparar');
}, e => {
  console.error(e.detalle);
  $('carga-texto').textContent = `No se pudo abrir HASIC. Revise la conexión y recargue la página. (${e.detalle || e.message})`;
});
