// Corre HASIC (Python) fuera del hilo de la página, para que el dibujo no se congele.
importScripts('python/pyodide.js');

const BASE = self.HASIC_BASE ?? new URL('python/', self.location).href;
const SITIO = '/lib/python3.13/site-packages/';
let py, tamanos;
const sesiones = {};  // una por modo: simple y complejo
const cargados = {};  // grupo -> promesa

async function traer(nombre, avisar) {
  const r = await fetch(BASE + nombre);
  if (!r.ok) throw new Error(`No se pudo descargar ${nombre} (${r.status}).`);
  if (!avisar || !r.body) return new Uint8Array(await r.arrayBuffer());
  const partes = [], lector = r.body.getReader();
  let total = 0;
  for (;;) {
    const {done, value} = await lector.read();
    if (done) break;
    partes.push(value); total += value.length; avisar(value.length);
  }
  const todo = new Uint8Array(total);
  let i = 0;
  for (const p of partes) { todo.set(p, i); i += p.length; }
  return todo;
}

const leerJson = bytes => JSON.parse(new TextDecoder().decode(bytes));

// Python espera su biblioteca estándar en un solo archivo: se arma aquí, sin comprimir.
function unir(textos) {
  const tabla = Uint32Array.from({length: 256}, (_, n) => {
    for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ (n >>> 1) : n >>> 1;
    return n;
  });
  const crc = b => { let c = ~0; for (const x of b) c = tabla[(c ^ x) & 255] ^ (c >>> 8); return ~c >>> 0; };
  const cod = new TextEncoder(), locales = [], centro = [];
  let pos = 0, largo = 0;
  const lista = Object.entries(textos);
  for (const [nombre, texto] of lista) {
    const n = cod.encode(nombre), d = cod.encode(texto), suma = crc(d);
    const campos = v => {  // campos comunes a las dos cabeceras: versión .. longitud del nombre
      v.u16(20).u16(0x0800).u16(0).u16(0).u16(0x5A21).u32(suma).u32(d.length).u32(d.length).u16(n.length).u16(0);
      return v;
    };
    const l = campos(escritor(30).u32(0x04034b50)).b;
    const c = campos(escritor(46).u32(0x02014b50).u16(20)).u16(0).u16(0).u16(0).u32(0).u32(pos).b;
    locales.push(l, n, d); centro.push(c, n);
    pos += 30 + n.length + d.length; largo += 46 + n.length;
  }
  const fin = escritor(22).u32(0x06054b50).u16(0).u16(0).u16(lista.length).u16(lista.length).u32(largo).u32(pos).u16(0).b;
  return new Blob([...locales, ...centro, fin]);
}

function escritor(n) {
  const b = new Uint8Array(n), v = new DataView(b.buffer);
  let i = 0;
  const e = {b, u16: x => { v.setUint16(i, x, true); i += 2; return e; },
             u32: x => { v.setUint32(i, x, true); i += 4; return e; }};
  return e;
}

async function instalar(grupo, avisar) {
  const {textos, archivos, ejemplos} = leerJson(await traer(`${grupo}.json`, avisar));
  const binarios = await Promise.all(
    Object.entries(archivos).map(async ([n, a]) => [n, await traer(a, avisar)]));
  for (const [n, datos] of [...Object.entries(textos), ...binarios]) {
    const ruta = SITIO + n;
    py.FS.mkdirTree(ruta.slice(0, ruta.lastIndexOf('/')));
    py.FS.writeFile(ruta, datos);
  }
  return ejemplos;
}

const asegurar = grupo => cargados[grupo] ??= instalar(grupo).catch(e => {
  delete cargados[grupo];
  throw e;
});

async function iniciar(modo, documento) {
  tamanos = leerJson(await traer('tamanos.json'));
  const propios = Object.entries(tamanos)
    .filter(([n]) => /^(biblioteca|calculo|hasic)\.json$|^modulos\/numpy|asm\.wasm$/.test(n));
  const total = propios.reduce((s, [, t]) => s + t, 0);
  let listo = 0;
  const avisar = n => { listo += n; postMessage({avance: Math.min(1, listo / total), mb: total / 1e6}); };
  const biblioteca = URL.createObjectURL(unir(leerJson(await traer('biblioteca.json', avisar)).textos));
  py = await loadPyodide({indexURL: BASE, stdLibURL: biblioteca, env: {MPLBACKEND: 'agg', HOME: '/tmp'}});
  URL.revokeObjectURL(biblioteca);
  avisar(tamanos['pyodide.asm.wasm']);
  const [, ejemplos] = await Promise.all([instalar('calculo', avisar), instalar('hasic', avisar)]);
  postMessage({avance: 1, mb: total / 1e6});
  py.runPython(`
import sys
from hasic.web import tabla
sys.modules["pandas"] = tabla  # ver hasic/web/tabla.py
from hasic.web.sesion import Sesion
from hasic.web.sesion_compleja import SesionCompleja
`);
  self.ejemplos = ejemplos;
  return {ejemplos, estado: entrar(modo, documento)};
}

// Abre un modo. Cada uno conserva su documento y su historial al pasar al otro.
const INICIAL = {simple: ['Sesion', 'interseccion_tipo'], complejo: ['SesionCompleja', 'cruce_carriles_separados']};
function entrar(modo, documento) {
  if (!sesiones[modo]) {
    const [clase, ejemplo] = INICIAL[modo], Clase = py.globals.get(clase);
    try {
      sesiones[modo] = Clase(documento || self.ejemplos[ejemplo]);
    } catch {  // lo guardado en este navegador ya no se puede leer
      sesiones[modo] = Clase(self.ejemplos[ejemplo]);
    }
  }
  return sesiones[modo].estado();
}

const motivo = e => {
  const t = String(e.message || e), marca = 'ErrorDeDatos: ';
  return t.includes(marca) ? t.slice(t.lastIndexOf(marca) + marca.length).trim() : null;
};

// Los mensajes se atienden de a uno y en orden.
let cola = Promise.resolve();
onmessage = ({data: {id, metodo, args, modo}}) => {
  if (metodo === 'preparar') {  // adelanta las descargas sin detener la edición
    asegurar('figuras').then(() => asegurar('informes')).catch(() => {}).then(() => postMessage({id}));
    return;
  }
  cola = cola.then(async () => {
    try {
      let valor;
      if (metodo === 'iniciar') valor = await iniciar(...args);
      else if (metodo === 'entrar') valor = entrar(...args);
      else {
        if (metodo === 'figura' || metodo === 'exportar') await asegurar('figuras');
        if (metodo === 'exportar') await asegurar('informes');
        valor = sesiones[modo][metodo](...args);
        if (valor?.toJs) { const p = valor; valor = p.toJs(); p.destroy(); }
      }
      postMessage({id, valor});
    } catch (e) {
      if (!motivo(e)) console.error(e);
      postMessage({id, error: motivo(e) ?? 'Ocurrió un error inesperado. Deshaga el último cambio e intente de nuevo.',
                   detalle: String(e.message || e)});
    }
  });
};
