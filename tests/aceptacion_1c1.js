'use strict';
// Prueba de aceptación de la Fase 1C.1 (distancia de la cebra y la línea de parada al anillo), sin red.
// Uso: node tests/aceptacion_1c1.js <carpeta de salida>      (requiere Playwright)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {RAIZ, iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');

(async () => {
  const {navegador, p, calculado, elegir, foto, ver, arrastrar, errores, red} = await iniciar(SALIDA);
  const informe = {navegador: await p.evaluate(() => navigator.userAgent), sistema: process.platform};
  const medir = () => p.evaluate(() => {
    const x = res.planes[plan], suma = i => x.seguridad.reduce((s, f) => s + f[i], 0);
    const tz = res.entretiempos.filas.flat().map(Number).filter(v => v > 0);
    return {X: res.cruces, M: res.convergencias, D: res.divergencias, 'Entretiempo mayor (s)': Math.max(...tz), 'Suma de entretiempos (s)': tz.reduce((a, b) => a + b, 0),
      'Amarillo por fase (s)': x.seguridad.map(f => f[0]).join(', '), 'Todo rojo por fase (s)': x.seguridad.map(f => f[1]).join(', '),
      'Amarillo y todo rojo (s)': suma(0) + suma(1), 'Tiempo perdido (s)': x.perdido, Fases: x.fases, Ciclo: x.ciclo, Saturación: x.saturacion, 'Demora (s/veh)': x.demora,
      Nivel: x.nivel, Incumplimientos: x.incumple, Advertencias: x.advierte, 'Cruce peatonal, verde mínimo y despeje': JSON.stringify(res.peatonal)};
  });
  const hallazgos = estado => p.evaluate(e => res.planes[plan].hallazgos.filas.filter(f => f[0] === e).map(f => f.slice(1, 4).join(' | ')), estado);
  const temas = async estado => (await hallazgos(estado)).map(h => h.split(' | ').slice(0, 2).join(' | '));
  const distancias = () => p.evaluate(() => est.inter.intersections[0].accesses.map(a => a.crosswalk.offset_m));
  const detalle = () => p.evaluate(() => { const c = res.detalle.columnas, k = n => c.indexOf(n);
    return res.detalle.filas.map(f => ['Despeja', 'Entra', 'Usuario', 'So (m)', 'tr (s)', 'Se (m)', 'te (s)', 'tz (s)', 'tz adoptado (s)'].map(n => f[k(n)])); });
  const cambio = () => p.textContent('#cambio');
  const abrir = async archivo => { await p.setInputFiles('#archivo', path.resolve(RAIZ, archivo)); await calculado(); };
  const poner = async valor => {
    const s = "#inspector [data-num*='\"crosswalk\",\"offset_m\"']";
    await p.fill(s, String(valor));
    await p.press(s, 'Tab');
    await calculado();
  };
  const igualar = async () => { await p.click("#inspector [data-op*='igualar_distancia']"); await calculado(); };

  await p.click('[data-ir=complejo]');
  await calculado();

  for (const [clave, archivo] of [['trafico', 'tests/datos/glorieta_1c1.json'], ['senda', 'tests/datos/glorieta_1c1_senda.json']]) {
    await abrir(archivo);
    await p.click('#b-ajustar');
    const x = informe[clave] = {};
    assert.deepStrictEqual(await distancias(), [20, 20, 20, 20]);
    x.A = await medir();
    x.incumplimientos_A = await hallazgos('No cumple');
    const advertenciasA = await temas('Advertencia');
    x.detalle_A = await detalle();
    assert(!advertenciasA.some(h => /Bloqueo/.test(h)));
    await elegir('linea', 'N');
    await foto(`${clave}_a_20_m`);

    // Con el campo del inspector de la línea de parada, y después en todos los accesos.
    await poner(5);
    assert.match(await p.textContent('#distancias'), /cebra a 5\.00 m, línea de parada a 8\.20 m y semáforos a 8\.20 m/);
    assert.deepStrictEqual(await distancias(), [5, 20, 20, 20]);
    x.cambio_un_acceso = await cambio();
    assert.match(x.cambio_un_acceso, /cebra de 20 a 5 m del anillo \(N\).*entretiempos? distintos?/);
    await p.click('#b-deshacer'); await calculado();
    assert.deepStrictEqual(await medir(), x.A);
    await p.evaluate(() => fijar(...[0, 1, 2, 3].map(i => [['intersections', 0, 'accesses', i, 'crosswalk', 'offset_m'], 5])));
    await calculado();
    x.B = await medir();
    x.cambio = await cambio();
    x.incumplimientos_B = await hallazgos('No cumple');
    x.detalle_B = await detalle();
    const advertenciasB = await temas('Advertencia');
    x.aparecen = advertenciasB.filter(h => !advertenciasA.includes(h));
    x.desaparecen = advertenciasA.filter(h => !advertenciasB.includes(h));
    await elegir('linea', 'N');
    await foto(`${clave}_a_5_m`);
    assert.strictEqual(x.aparecen.filter(h => /Bloqueo del anillo por cola/.test(h)).length, 4);
    assert.deepStrictEqual(x.incumplimientos_A.map(h => h.split(' | ').slice(0, 2).join()), x.incumplimientos_B.map(h => h.split(' | ').slice(0, 2).join()));
    assert.notDeepStrictEqual(x.detalle_A, x.detalle_B);
    assert.notStrictEqual(x.A['Suma de entretiempos (s)'], x.B['Suma de entretiempos (s)']);
    assert.notStrictEqual(x.A.Ciclo, x.B.Ciclo);
    assert.notStrictEqual(x.A['Demora (s/veh)'], x.B['Demora (s/veh)']);
    assert(x.A.Ciclo >= 60 && x.A.Ciclo <= 200 && x.B.Ciclo >= 60 && x.B.Ciclo <= 200);
    assert.match(x.cambio, /entretiempos distintos.*tiempo perdido \d+ → \d+.*ciclo \d+ → \d+.*advertencias \d+ → \d+/);
    await ver('Diagnóstico');
    assert.match(await p.textContent('#diagnostico-cambio'), /Aparecen con el último cambio:.*Bloqueo del anillo por cola/);
    await foto(`${clave}_diagnostico`);
    await ver('Dibujo');

    // Al guardar y volver a abrir, los resultados son los mismos.
    const texto = await p.evaluate(() => pedir('documento'));
    const archivoB = path.join(SALIDA, `glorieta_${clave}_a_5_m.json`);
    fs.writeFileSync(archivoB, texto);
    await abrir(archivoB);
    assert.deepStrictEqual(await medir(), x.B);

    // Arrastrar la línea de parada 15 m lleva la cebra y los semáforos, y da lo mismo que escribir el número.
    await abrir(archivo);
    await p.click('#b-ajustar');
    await elegir('anillo');
    await arrastrar("c => c.tipo === 'linea' && /parada O/.test(c.ayuda)", (x, y) => [x + 15, y]);
    await calculado();
    const d = (await distancias())[await p.evaluate(() => est.inter.intersections[0].accesses.findIndex(a => a.id === 'O'))];
    assert(Math.abs(d - 5) <= 0.5, String(d));
    x.cambio_al_arrastrar = await cambio();
    assert.match(x.cambio_al_arrastrar, /cebra de 20 a .* m del anillo \(O\)/);
    // El botón lleva esa distancia a los demás accesos.
    await elegir('semaforos', 'O');
    await poner(5);
    await igualar();
    assert.deepStrictEqual(await distancias(), [5, 5, 5, 5]);
    assert.deepStrictEqual(await medir(), x.B);
  }

  assert.deepStrictEqual(errores, []);
  assert.deepStrictEqual(red, []);
  informe.errores = errores; informe.solicitudes_de_red = red;
  fs.writeFileSync(path.join(SALIDA, 'informe.json'), JSON.stringify(informe, null, 2) + '\n');
  for (const k of ['trafico', 'senda']) { console.log(k); console.table({A: informe[k].A, B: informe[k].B}); console.log(informe[k].cambio, informe[k].cambio_un_acceso, informe[k].aparecen, informe[k].desaparecen, informe[k].incumplimientos_A); }
  console.log(informe.sistema, informe.navegador);
  await navegador.close();
})().catch(e => { console.error(e); process.exit(1); });
