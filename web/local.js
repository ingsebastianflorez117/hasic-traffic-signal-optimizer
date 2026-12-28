'use strict';
// Solo en hasic.html: crea el trabajador con el código y el paquete que vienen en la página.
function crearTrabajador() {
  const texto = id => document.getElementById(id).textContent;
  const w = new Worker(URL.createObjectURL(new Blob([texto('arranque')], {type: 'text/javascript'})));
  (async () => {
    const b64 = atob(texto('paquete').trim()), bytes = new Uint8Array(b64.length);
    for (let i = 0; i < b64.length; i++) bytes[i] = b64.charCodeAt(i);
    const flujo = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
    const paquete = await new Response(flujo).arrayBuffer();
    document.getElementById('paquete').remove();
    w.postMessage({paquete}, [paquete]);
  })().catch(e => {
    document.getElementById('carga-texto').textContent = `No se pudo leer hasic.html. Descárguelo de nuevo y use una versión reciente de Edge, Chrome o Firefox. (${e.message})`;
  });
  return w;
}
