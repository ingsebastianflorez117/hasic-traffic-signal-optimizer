'use strict';
// Panel de la guía de uso. El texto sale de docs/guia_de_uso.md: web/construir.py lo deja en GUIA (guia_texto.js).
const LUGAR_EN_GUIA = {acceso: 'acceso', carril: 'carril', cebra: 'cebra', separador: 'separador', linea: 'línea-de-parada-y-semáforos',
  semaforos: 'línea-de-parada-y-semáforos', isla: 'isla', anillo: 'glorieta-isla-central-y-anillo'};
const sinTildes = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

function verGuia(abierta) {
  if (abierta && !$('guia-texto').firstChild) $('guia-texto').innerHTML = GUIA;
  $('guia').hidden = !abierta;
  document.body.classList.toggle('con-guia', abierta);
  $('b-guia').setAttribute('aria-pressed', abierta);
  if (!abierta) $('b-guia').focus();
}
function buscarEnGuia() {
  const palabras = sinTildes($('guia-buscar').value).split(/\s+/).filter(Boolean);
  let hay = 0;
  document.querySelectorAll('#guia-texto > *').forEach(s => {
    s.hidden = !!palabras.length && (s.tagName !== 'SECTION' || !palabras.every(w => sinTildes(s.textContent).includes(w)));
    if (!s.hidden && s.tagName === 'SECTION') hay++;
  });
  $('guia-nada').hidden = !palabras.length || !!hay;
  $('guia-texto').parentElement.scrollTop = 0;
}
function irEnGuia(lugar) {
  verGuia(true);
  if ($('guia-buscar').value) { $('guia-buscar').value = ''; buscarEnGuia(); }
  $(`guia-${lugar}`)?.scrollIntoView();
}
$('b-guia').onclick = () => verGuia($('guia').hidden);
$('guia-cerrar').onclick = () => verGuia(false);
$('guia-buscar').oninput = buscarEnGuia;
$('guia').addEventListener('keydown', e => { if (e.key === 'Escape') verGuia(false); });
$('guia-texto').addEventListener('click', e => {
  const enlace = e.target.closest('a'), ejemplo = e.target.dataset.guiaAbrir;
  if (enlace) { e.preventDefault(); irEnGuia(decodeURIComponent(enlace.getAttribute('href').slice(1))); }
  else if (ejemplo) {
    abrirTexto(ejemplos[ejemplo], 'Ejemplo de la guía abierto.');
    if (innerWidth <= 1000) { verGuia(false); verVista('resultados'); }  // en pantallas angostas la guía tapa el dibujo
  }
});
$('panel').addEventListener('click', e => { if (e.target.id === 'b-guia-elemento') irEnGuia(LUGAR_EN_GUIA[est.sel[0]]); });
