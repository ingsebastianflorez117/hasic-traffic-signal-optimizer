// Primer código del trabajador en hasic.html, donde no hay archivos que pedir: recibe el paquete
// que viene dentro de la página y hace que trabajador.js lo lea como si lo descargara.
const MIMOS = {json: 'application/json', wasm: 'application/wasm', js: 'text/javascript'};
const enEspera = [];
self.HASIC_BASE = 'https://hasic.invalid/python/';  // dirección ficticia; nada sale a la red

onmessage = ({data}) => {
  if (!data.paquete) { enEspera.push(data); return; }
  const largo = new DataView(data.paquete).getUint32(0, true);
  const indice = JSON.parse(new TextDecoder().decode(new Uint8Array(data.paquete, 4, largo)));
  const archivo = nombre => {
    const [inicio, tamano] = indice[nombre] ?? [];
    if (inicio === undefined) throw new Error(`El archivo hasic.html no contiene ${nombre}.`);
    return new Blob([new Uint8Array(data.paquete, 4 + largo + inicio, tamano)],
                    {type: MIMOS[nombre.split('.').pop()] ?? 'application/octet-stream'});
  };
  const pedirRed = self.fetch.bind(self), importar = self.importScripts.bind(self);
  const nombreDe = url => String(url).replace(self.HASIC_BASE, 'python/');
  self.fetch = async (url, opciones) => {
    if (String(url).startsWith('blob:')) return pedirRed(url, opciones);
    const a = archivo(nombreDe(url));
    return new Response(a, {headers: {'content-type': a.type}});
  };
  self.importScripts = (...urls) => urls.forEach(u => {
    const direccion = URL.createObjectURL(archivo(nombreDe(u)));
    importar(direccion);
    URL.revokeObjectURL(direccion);
  });
  importScripts('trabajador.js');  // pone su propio onmessage
  for (const m of enEspera) self.onmessage({data: m});
};
