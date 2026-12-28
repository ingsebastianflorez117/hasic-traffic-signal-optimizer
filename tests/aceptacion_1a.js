'use strict';
// Prueba de aceptación de la Fase 1A sobre web/hasic.html, abierta como archivo y sin red.
// Uso: node tests/aceptacion_1a.js <carpeta de salida>      (requiere Playwright)
// Todo se hace con los botones, campos y arrastres de la página. Deja capturas y resultados.json.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {pathToFileURL} = require('url');
const {chromium} = require('playwright');

const RAIZ = path.join(__dirname, '..');
const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');
const EJEMPLO = JSON.parse(fs.readFileSync(path.join(RAIZ, 'data/v2/cruce_brt_bici.json'), 'utf8'));
const RUTA = 'intersections-0-accesses';

(async () => {
  fs.mkdirSync(SALIDA, {recursive: true});
  const navegador = await chromium.launch();
  const contexto = await navegador.newContext({
    viewport: {width: 1500, height: 950}, deviceScaleFactor: 2, offline: true, acceptDownloads: true});
  const errores = [], red = [];
  const abrir = async archivo => {
    const p = await contexto.newPage();
    p.on('pageerror', e => errores.push(e.message));
    p.on('request', r => { if (!/^(file|blob|data):/.test(r.url())) red.push(r.url()); });
    await p.goto(pathToFileURL(path.join(RAIZ, archivo)).href);
    await p.waitForFunction(() => document.getElementById('carga').hidden, null, {timeout: 90000});
    return p;
  };
  const p = await abrir('web/hasic.html');
  const calculado = async () => {
    await p.waitForTimeout(700);
    await p.waitForFunction(() => !document.querySelector('#resumen.viejo') && !!res, null, {timeout: 60000});
  };
  const escribir = async (selector, valor) => {
    await p.fill(selector, String(valor));
    await p.press(selector, 'Tab');
    await p.waitForTimeout(60);
  };
  const datos = () => p.evaluate(() => {
    const x = res.planes[plan];
    return {X: res.cruces, M: res.convergencias, ciclo: x.ciclo, fases: x.fases, saturacion: x.saturacion,
      incumplimientos: x.incumple, planeamiento: x.planeamiento, por_usuario: res.por_usuario,
      hallazgos: x.hallazgos.filas.map(f => f.join(' | '))};
  });
  const foto = async nombre => {
    await p.waitForFunction(() => document.getElementById('nota').hidden !== false, null, {timeout: 9000}).catch(() => {});
    await p.screenshot({path: path.join(SALIDA, `${nombre}.png`)});
  };
  const ver = async pestana => { await p.click(`#p-resultados [data-tab="${pestana}"]`); await p.waitForTimeout(500); };
  const informe = {navegador: `Chromium ${navegador.version()}`};

  // Paso 2: intersección nueva, cuatro accesos con mixto, BRT y bici, y cebras de 1,2 m.
  await p.click('[data-ir=complejo]');
  await p.click('#b-archivo');
  await p.click('#b-nueva');
  await calculado();
  const accesos = await p.evaluate(() => est.accesos.map(a => a[0]));
  for (const [i, a] of accesos.entries()) {
    await p.selectOption('#elegir', a);
    for (const sentido of ['in', 'out']) for (const tipo of ['brt', 'bici']) {
      await p.click(`[data-op='${JSON.stringify(['agregar_carril', a, sentido, tipo])}']`);
      await p.waitForTimeout(80);
    }
    await escribir(`#f-${RUTA}-${i}-length_m`, 45);
    await escribir(`#f-${RUTA}-${i}-crosswalk-width_m`, 1.2);
    await escribir(`#f-${RUTA}-${i}-crosswalk-pedestrians_per_hour`, 300);
  }
  await p.click('#p-datos [data-tab="Volúmenes"]');
  for (const [i, a] of accesos.entries()) {
    const v = EJEMPLO.intersections[0].accesses.find(x => x.id === a).volumes;
    for (const [usuario, movimientos] of Object.entries(v)) for (const [m, campos] of Object.entries(movimientos)) {
      for (const [campo, n] of Object.entries(campos)) {
        if (n) await escribir(`[data-celda='${JSON.stringify(['intersections', 0, 'accesses', i, 'volumes', usuario, m, campo])}']`, n);
      }
    }
  }
  await p.click('#p-datos [data-tab="Acceso"]');
  await p.selectOption('#elegir', 'N');
  await calculado();

  // Paso 3: resultados de partida.
  informe.base = await datos();
  await foto('01_base_dibujo');
  await p.check('#ver-conflictos');
  await p.waitForTimeout(500);
  await foto('02_base_conflictos');
  await p.uncheck('#ver-conflictos');
  await ver('Planeamiento');
  await foto('03_base_planeamiento');
  await ver('Dibujo');

  // Paso 4: el carril BRT del acceso Norte pasa a mixto.
  await p.selectOption('[id="t-in-0"]', 'mixed');
  await calculado();
  informe.brt_a_mixto = await datos();
  await foto('04_brt_a_mixto');
  await p.click('#b-deshacer');
  await calculado();
  assert.deepStrictEqual(await datos(), informe.base, 'Deshacer debe devolver los resultados de partida');

  // Paso 5: se arrastra el acceso Norte de 90° a 75° sobre el dibujo.
  const desde = await p.evaluate(() => {
    const c = est.controles.find(x => x.tipo === 'rumbo'), r = plano.getBoundingClientRect(), k = escala();
    const px = (x, y) => [r.left + r.width / 2 + (x - vista.x) * k, r.top + r.height / 2 + (y - vista.y) * k];
    const radio = Math.hypot(c.x, c.y), g = 75 * Math.PI / 180;
    return [px(c.x, c.y), px(radio * Math.cos(g), -radio * Math.sin(g))];
  });
  await p.mouse.move(...desde[0]);
  await p.mouse.down();
  await p.mouse.move(...desde[1], {steps: 8});
  await p.mouse.up();
  await calculado();
  assert.strictEqual(await p.evaluate(() => est.inter.intersections[0].accesses[0].angle_deg), 75);
  informe.angulo_75 = await datos();
  await foto('05_norte_a_75');

  // Paso 6: guardar, empezar otra intersección y volver a abrir el archivo.
  const estado = () => p.evaluate(() => JSON.stringify([est.formas, est.inter, res]));
  const antes = await estado();
  await p.click('#b-archivo');
  const [descarga] = await Promise.all([p.waitForEvent('download'), p.click('#b-guardar')]);
  const archivo = path.join(SALIDA, 'aceptacion.json');
  await descarga.saveAs(archivo);
  await p.click('#b-archivo');
  await p.click('#b-nueva');
  await calculado();
  assert.notStrictEqual(await estado(), antes);
  await p.setInputFiles('#archivo', archivo);
  await calculado();
  assert.strictEqual(await estado(), antes, 'El dibujo, el JSON y los cálculos deben ser idénticos');
  informe.recarga_identica = true;
  await foto('06_json_recargado');
  await ver('Conflictos');
  await p.waitForTimeout(1500);
  await foto('07_tabla_conflictos');

  for (const t of ['pdf', 'xlsx']) {
    const [d] = await Promise.all([p.waitForEvent('download', {timeout: 60000}), p.click(`#b-${t}`)]);
    await d.saveAs(path.join(SALIDA, `aceptacion.${t}`));
  }

  // Paso 1: el respaldo sigue abriendo sin conexión.
  await p.close();
  const v1 = await abrir('web/v1/hasic.html');
  await v1.waitForFunction(() => /Ciclo/.test(document.getElementById('resumen').textContent), null, {timeout: 60000});
  informe.v1 = await v1.evaluate(() => document.getElementById('resumen').innerText.replace(/\s+/g, ' '));
  await v1.screenshot({path: path.join(SALIDA, '00_respaldo_v1.png')});

  informe.errores = errores;
  informe.solicitudes_de_red = red;
  assert.deepStrictEqual([errores, red], [[], []]);
  const {base, brt_a_mixto: mixto, angulo_75: giro} = informe;
  assert(mixto.X !== base.X && mixto.ciclo !== base.ciclo && giro.X !== base.X);
  fs.writeFileSync(path.join(SALIDA, 'resultados.json'), JSON.stringify(informe, null, 1) + '\n');
  for (const [n, d] of Object.entries({base, mixto, giro})) console.log(n, d.X, d.M, d.ciclo, d.fases, d.saturacion, JSON.stringify(d.planeamiento.filas));
  console.log('v1', informe.v1);
  await navegador.close();
})().catch(e => { console.error('FALLA', e.message); process.exit(1); });
