'use strict';
// Prueba de aceptación de la versión 0.8.0 (cicloruta por el separador y junto al andén, canal de la derecha
// con su cruce, desplazamiento del acceso y figura del semáforo), sin red.
// Uso: node tests/aceptacion_1e.js <carpeta de salida>      (requiere Playwright)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');

(async () => {
  const {navegador, p, calculado, elegir, foto, escribir, errores, red} = await iniciar(SALIDA);
  const acceso = a => p.evaluate(a => est.inter.intersections[0].accesses.find(x => x.id === a), a);
  const grupos = () => p.evaluate(() => [...res.entretiempos.columnas]);
  const entretiempos = () => p.evaluate(() => JSON.stringify([res.entretiempos.columnas, res.entretiempos.filas]));
  const deshacer = async () => { await p.click('#b-deshacer'); await calculado(); };
  const campo = nombre => `#inspector [data-num*='"${nombre}"']`;

  await p.click('[data-ir=complejo]');
  await calculado();
  await p.evaluate(() => document.getElementById('b-nueva').click());
  await calculado();

  // Cicloruta junto al andén: se dibuja y no cambia el cálculo.
  await elegir('acceso', 'E');
  const antes = await entretiempos();
  await p.check('#senda-in');
  await calculado();
  await p.check('#senda-out');
  await calculado();
  assert.strictEqual((await acceso('E')).side_paths.length, 2);
  assert.strictEqual(await entretiempos(), antes);
  await foto('cicloruta_lateral');

  // Cicloruta por el separador: con una sola punta es geometría; con las dos aparecen los grupos 41 y 42.
  await elegir('acceso', 'N');
  await p.check('#ciclo-central');
  await calculado();
  assert(!(await grupos()).includes('41'));
  await elegir('acceso', 'S');
  await p.check('#ciclo-central');
  await calculado();
  for (const g of ['41', '42']) assert((await grupos()).includes(g), g);
  await foto('cicloruta_central');
  await elegir('cebra', 'N');
  await p.check('#mitades');
  await calculado();
  assert.strictEqual((await acceso('N')).splitter_island.enabled, false);  // la plataforma central es el refugio
  assert((await grupos()).includes('32'));
  await elegir('acceso', 'S');
  await p.uncheck('#ciclo-central');
  await calculado();
  assert(!(await grupos()).includes('41'));
  assert((await acceso('S')).splitter_island.enabled);

  // Canal de la derecha: su cruce se puede correr por la curva o quitar.
  await elegir('acceso', 'E');
  await p.click("#inspector [data-op*='canal_derecha']");
  await calculado();
  assert((await grupos()).includes('294'));
  await foto('canal');
  await p.uncheck("#inspector [data-marca*='right_turn_channel'][data-marca*='crosswalk']");
  await calculado();
  assert(!(await grupos()).includes('294'));
  await deshacer();
  assert((await grupos()).includes('294'));

  // Desplazamiento lateral: el acceso se corre y se deshace.
  await escribir(campo('lateral_shift_m'), 4);
  await calculado();
  assert.strictEqual((await acceso('E')).lateral_shift_m, 4);
  await foto('desplazamiento');
  await deshacer();
  assert.strictEqual((await acceso('E')).lateral_shift_m, 0);

  assert.deepStrictEqual(errores, []);
  assert.deepStrictEqual(red, []);
  fs.writeFileSync(path.join(SALIDA, 'resultados.json'), JSON.stringify({navegador: await p.evaluate(() => navigator.userAgent), correcto: true}, null, 2));
  await navegador.close();
  console.log('Aceptación 0.8.0: correcta');
})().catch(e => { console.error(e); process.exit(1); });
