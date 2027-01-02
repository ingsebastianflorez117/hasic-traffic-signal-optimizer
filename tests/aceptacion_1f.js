'use strict';
// Prueba de aceptación de las versiones 0.9.0 y 0.10.0 (.sig para PTV Vissim y planeamiento en PDF), sin red.
// Uso: node tests/aceptacion_1f.js <carpeta de salida>      (requiere Playwright)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');

(async () => {
  const {navegador, p, calculado, ver, foto, errores, red} = await iniciar(SALIDA);
  const bajar = async selector => {
    const [d] = await Promise.all([p.waitForEvent('download'), p.click(selector)]);
    const ruta = path.join(SALIDA, d.suggestedFilename());
    await d.saveAs(ruta);
    return [ruta, fs.readFileSync(ruta, 'utf8')];
  };
  const cuantos = (texto, t) => texto.split(`<${t} `).length - 1;

  await p.click('[data-ir=complejo]');
  await calculado();
  await p.evaluate(() => document.querySelector('[data-ejemplo=avenida_por_mitades]').click());
  await calculado();

  // Archivo nuevo: un programa por alternativa y la matriz asignada.
  const [nuevo, texto] = await bajar('#b-sig');
  assert(nuevo.endsWith('.sig'));
  assert.strictEqual(cuantos(texto, 'prog'), await p.evaluate(() => res.planes.length));
  assert.strictEqual(cuantos(texto, 'intergreenmatrix'), 1);
  assert(cuantos(texto, 'intergreen') > 0);

  // claude.ai rechaza la extensión .sig: se entrega el mismo contenido como .sig.txt y se explica.
  await p.evaluate(() => {
    window.descargasReales = descargas;
    window.entregados = [];
    descargas = {async save(a) {
      if (a.filename.endsWith('.sig')) throw Object.assign(new Error('extensión'), {code: 'rejected_extension'});
      window.entregados.push([a.filename, a.data]);
    }};
  });
  await p.click('#b-sig');
  await p.waitForFunction(() => window.entregados.length && document.getElementById('nota').textContent.includes('.sig.txt'));
  const entregados = await p.evaluate(() => { descargas = window.descargasReales; return window.entregados; });
  assert.deepStrictEqual(entregados, [[`${path.basename(nuevo)}.txt`, texto]]);

  await ver('Vissim');
  await foto('vissim_nuevo');

  // Uno existente, sin matriz y con una entrada adelantada: se revisa y se completa.
  const viejo = path.join(SALIDA, 'existente.sig');
  fs.writeFileSync(viejo, texto.replace(/<intergreenmatrices>[\s\S]*<\/intergreenmatrices>/, '<intergreenmatrices />')
    .replace(/display="3" begin="(\d+)"/, (_, t) => `display="3" begin="${(+t || 60000) - 3000}"`));
  await p.setInputFiles('#archivo-sig', viejo);
  await calculado();
  await p.waitForSelector('#sig-nombre');
  assert(await p.evaluate(() => res.sig.filas.filas.length) > 0);
  await foto('vissim_existente');
  const [ruta, completo] = await bajar('[data-sig=completo]');
  assert.strictEqual(path.basename(ruta), 'existente_hasic.sig');
  assert.strictEqual(cuantos(completo, 'intergreenmatrix'), 1);
  assert.strictEqual(cuantos(completo, 'prog'), cuantos(texto, 'prog') + 1);

  // Un archivo que no es .sig se rechaza y conserva el abierto. Quitarlo y abrir otro documento lo borran.
  const malo = path.join(SALIDA, 'malo.sig');
  fs.writeFileSync(malo, '{}');
  await p.setInputFiles('#archivo-sig', malo);
  await p.waitForFunction(() => /no es un \.sig/.test(document.getElementById('nota').textContent));
  assert.strictEqual(await p.evaluate(() => res.sig.nombre), 'existente.sig');
  await p.click('[data-sig=quitar]');
  await calculado();
  assert.strictEqual(await p.evaluate(() => res.sig), null);

  // Planeamiento en PDF.
  const [plan, pdf] = await bajar('#b-plan');
  assert(plan.endsWith('_planeamiento.pdf') && pdf.startsWith('%PDF'));

  // También en la intersección sencilla.
  await p.click('[data-ir=simple]');
  await calculado();
  const [, sencillo] = await bajar('#b-sig');
  assert(cuantos(sencillo, 'prog') > 0);

  assert.deepStrictEqual(errores, []);
  assert.deepStrictEqual(red, []);
  fs.writeFileSync(path.join(SALIDA, 'resultados.json'), JSON.stringify({navegador: await p.evaluate(() => navigator.userAgent), correcto: true}, null, 2));
  await navegador.close();
  console.log('Aceptación 0.9.0 y 0.10.0: correcta');
})().catch(e => { console.error(e); process.exit(1); });
