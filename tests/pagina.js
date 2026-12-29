'use strict';
// Abre web/hasic.html como archivo local y sin red, y da a las pruebas de aceptación las acciones de
// una persona: elegir, escribir y arrastrar. Requiere Playwright.
const fs = require('fs');
const path = require('path');
const {pathToFileURL} = require('url');
const {chromium} = require('playwright');

const RAIZ = path.join(__dirname, '..');

async function iniciar(salida) {
  fs.mkdirSync(salida, {recursive: true});
  // HASIC_NAVEGADOR=msedge usa el Edge instalado, como en Windows.
  const navegador = await chromium.launch({channel: process.env.HASIC_NAVEGADOR || undefined});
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
    await p.waitForFunction(() => !document.querySelector('#resumen.viejo') && !espera.size && !!res, null, {timeout: 60000});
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
    await p.screenshot({path: path.join(salida, `${nombre}.png`)});
  };
  const ver = async pestana => { await p.click(`#p-resultados [data-tab="${pestana}"]`); await p.waitForTimeout(500); };
  const elegir = async (...sel) => {
    await p.selectOption('#elemento', JSON.stringify(sel));
    await p.waitForFunction(s => JSON.stringify(est.sel) === s, JSON.stringify(sel));
  };
  // Píxel de la pantalla que corresponde a un punto del dibujo, en metros (y hacia abajo).
  const pixel = (x, y) => p.evaluate(([x, y]) => {
    const r = plano.getBoundingClientRect(), k = escala();
    return [r.left + r.width / 2 + (x - vista.x) * k, r.top + r.height / 2 + (y - vista.y) * k];
  }, [x, y]);
  // Arrastra el control que cumple `cual` hasta el punto que da `hasta(x, y)`; `toma` corre el punto de agarre.
  const arrastrar = async (cual, hasta, toma = [0, 0]) => {
    const [x, y] = await p.evaluate(f => { const c = est.controles.find(eval(f)); return [c.x, c.y]; }, `(${cual})`);
    const [x1, y1] = hasta(x, y);
    await p.mouse.move(...await pixel(x + toma[0], y + toma[1]));
    await p.mouse.down();
    await p.mouse.move(...await pixel(x1 + toma[0], y1 + toma[1]), {steps: 8});
    await p.mouse.up();
  };
  return {navegador, p, abrir, calculado, escribir, elegir, datos, foto, ver, pixel, arrastrar, errores, red};
}

module.exports = {RAIZ, iniciar};
