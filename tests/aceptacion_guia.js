'use strict';
// Arma desde cero los ejemplos de docs/guia_de_uso.md, con los mismos controles y nombres que dice la guía, y los
// compara con data/v2/guia_*.json. Así la guía no puede pedir algo que el editor ya no haga.
// Uso: node tests/aceptacion_guia.js <carpeta de salida> [ejemplo...]      (requiere Playwright)
// Con GUIA_ESCRIBIR=1 guarda los ejemplos y las figuras en vez de compararlos.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {iniciar, RAIZ} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');
const ESCRIBIR = process.env.GUIA_ESCRIBIR === '1';
const FIGURAS = path.join(RAIZ, 'docs/img/guia');

(async () => {
  const {navegador, p, calculado, elegir, arrastrar, pixel, errores, red} = await iniciar(SALIDA);
  const cruce = () => p.evaluate(() => est.inter.intersections[0]);
  const acceso = async a => (await cruce()).accesses.find(x => x.id === a);
  const firma = () => p.evaluate(() => JSON.stringify([est.inter, est.sel]));
  // Espera el efecto de una acción; si abre la ventana de movimientos sin carril, acepta lo que propone.
  const tras = async antes => {
    await p.waitForFunction(f => JSON.stringify([est.inter, est.sel]) !== f || document.getElementById('impacto').open, antes, {timeout: 20000});
    if (await p.evaluate(() => document.getElementById('impacto').open)) {
      await p.click('#impacto >> text="Aplicar y recalcular"');
      await p.waitForFunction(f => JSON.stringify([est.inter, est.sel]) !== f, antes, {timeout: 20000});
    }
  };
  const hacer = async accion => { const antes = await firma(); await accion(); await tras(antes); };
  const boton = texto => hacer(() => p.locator('#panel').getByRole('button', {name: texto, exact: true}).first().click());
  const control = (titulo, donde = '#inspector') => p.locator(`${donde} .campo`).filter({has: p.locator('label', {hasText: new RegExp(`^${titulo.replace(/[()+.]/g, '\\$&')}`)})}).first();
  const campo = async (titulo, valor, donde) => {
    const c = control(titulo, donde).locator('input');
    if (Number(await c.inputValue()) === valor) return;
    await hacer(async () => { await c.fill(String(valor)); await c.press('Tab'); });
  };
  const lista = (titulo, opcion) => hacer(() => control(titulo).locator('select').selectOption({label: opcion}));
  const casilla = async (texto, si = true) => {
    const c = p.locator('#inspector label', {hasText: texto}).first().locator('input');
    if (await c.isChecked() !== si) await hacer(() => c.click());
  };
  // Deja marcados en el carril exactamente esos códigos.
  const movimientos = async (a, i, ...codigos) => {
    await elegir('carril', a, 'in', i);
    const tiene = () => acceso(a).then(x => x.lanes.find(c => c.direction === 'in' && c.index === i).movements);
    for (const m of codigos) if (!(await tiene()).includes(m)) await hacer(() => p.click(`#m-${m.replace(/[()>]/g, '\\$&')}`));
    for (const m of await tiene()) if (!codigos.includes(m)) await hacer(() => p.click(`#m-${m.replace(/[()>]/g, '\\$&')}`));
  };
  const menu = async (x, y, texto) => {
    await p.mouse.click(...await pixel(x, y), {button: 'right'});
    await p.waitForSelector('#contexto:not([hidden])');
    await hacer(() => p.locator('#contexto').getByText(texto, {exact: true}).click());
  };
  const pestana = nombre => p.click(`#p-datos [data-tab="${nombre}"]`);
  // Volumen de cada movimiento: [livianos, buses, camiones, motos], por el código con que empieza su fila.
  const volumenes = async filas => {
    await pestana('Volúmenes');
    const codigos = await p.evaluate(() => [...document.querySelectorAll('[id^=v-][id$="-0"]')].map(e => e.closest('tr').querySelector('th').textContent.trim().split(/\s+/)[0]));
    for (const [codigo, valores] of Object.entries(filas)) {
      const n = codigos.indexOf(codigo);
      assert(n >= 0, `No hay fila para ${codigo}: ${codigos}`);
      for (const [j, v] of valores.entries()) if (v) await hacer(async () => { await p.fill(`#v-${n}-${j}`, String(v)); await p.press(`#v-${n}-${j}`, 'Tab'); });
    }
    await pestana('Elementos');
  };
  const nombrar = async nombre => {
    await pestana('Proyecto');
    await hacer(async () => { await p.fill('#f-project-name', nombre); await p.press('#f-project-name', 'Tab'); });
    await pestana('Elementos');
  };
  const nueva = async (texto = 'Nueva intersección') => {
    await pestana('Elementos');
    await p.click('#b-archivo');
    await hacer(() => p.click(`#m-archivo >> text="${texto}"`));
  };
  // Figura de la guía: el dibujo tal como lo muestra HASIC, con números junto a algunos controles si se piden.
  const figura = async (nombre, sel, marcas, encuadre) => {
    if (sel) await elegir(...sel);
    await p.click('#b-ajustar');
    const svg = await p.evaluate(([marcas, encuadre]) => {
      const [x, y, w, h] = plano.getAttribute('viewBox').split(' ').map(Number), lado = encuadre?.[2] ?? Math.min(w, h) * (est.inter.intersections[0].roundabout ? 0.85 : 0.8);
      const [cx, cy] = encuadre ?? [x + w / 2, y + h / 2];
      let dibujo = plano.innerHTML;
      const r = lado / 55;
      (marcas ?? []).forEach(([cual, dx, dy], i) => {
        const c = est.controles.find(eval(cual)), [a, b] = [c.x + dx * r, c.y + dy * r];
        dibujo += `<line x1="${c.x}" y1="${c.y}" x2="${a}" y2="${b}" stroke="#7a1fa2" stroke-width="${r / 7}"/><circle cx="${a}" cy="${b}" r="${r}" fill="#7a1fa2"/><text x="${a}" y="${b}" font-size="${r * 1.3}" font-weight="800" fill="#fff">${i + 1}</text>`;
      });
      dibujo = dibujo.replace(/<text class="rotulo"[^>]*>[^<]*×[^<]*<\/text>/g, '');
      if (!marcas) dibujo = dibujo.replace(/<rect class="control[^]*?<\/rect>/g, '');
      const caja = [cx - lado * 0.62, cy - lado / 2, lado * 1.24, lado].map(n => +n.toFixed(2));
      return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${caja.join(' ')}" width="992" height="800"><style>text{font-family:Overpass,"Segoe UI",Arial,sans-serif;text-anchor:middle;dominant-baseline:central}.control{fill:#2a78d6;stroke:#fff}</style><rect x="${caja[0]}" y="${caja[1]}" width="${caja[2]}" height="${caja[3]}" fill="#eef0ea"/>${
        dibujo.replace(/\d+\.\d{3,}/g, n => (+n).toFixed(2)).replace(/ class="rotulo"/g, '').replace(/<title>[^<]*<\/title>/g, '')}</svg>\n`;
    }, [marcas, encuadre]);
    fs.writeFileSync(path.join(ESCRIBIR ? FIGURAS : SALIDA, `${nombre}.svg`), svg);
  };

  const EJEMPLOS = {
    // Sección 3 de la guía: el recorrido completo.
    async guia_avenida_y_calle() {
      await nueva();
      await figura('controles', ['acceso', 'S'], [["c => c.tipo === 'rumbo'", 3, 0], ["c => c.tipo === 'largo'", 3, 0], ["c => c.tipo === 'carril'", 3, 0],
        ["c => c.tipo === 'salida'", -3, 0], ["c => c.tipo === 'retranqueo'", 0, -2.6], ["c => c.tipo === 'largo_cebra'", 3, 0], ["c => c.tipo === 'detencion'", 2.4, 2.4], ["c => c.tipo === 'cebra'", -4, 2]], [0, 27, 76]);
      await nombrar('Avenida con calle local');
      for (const a of ['O', 'E']) {
        await elegir('acceso', a);
        await boton('+ Mixto');  // el primero es el de entrada
        await elegir('acceso', a);
        await hacer(() => p.locator('#inspector .fila', {hasText: 'Agregar carril de salida'}).getByRole('button', {name: '+ Mixto'}).click());
        await elegir('acceso', a);
        await boton('+ Separador');
        await campo('Ancho', 3);
        await campo('Longitud', 20);
        await campo('Posición longitudinal', 13);
      }
      await movimientos('O', 0, '7', '3');
      await movimientos('O', 1, '3', '9(3)');
      await movimientos('E', 0, '8', '4');
      await movimientos('E', 1, '4', '9(4)');
      await figura('paso_carriles', ['separador', 'O']);
      for (const a of ['O', 'E']) {
        await elegir('cebra', a);
        await campo('Ancho', 4);
        await campo('Retranqueo', 3.5);
        await casilla('Cruzar por mitades');
        await elegir('cebra', a);
        await campo('Volumen peatonal', 200);
      }
      for (const a of ['N', 'S']) {
        await elegir('cebra', a);
        await campo('Ancho', 3);
        await campo('Volumen peatonal', 150);
        await elegir('acceso', a);
        await campo('Velocidad', 30);
      }
      await volumenes({'3': [420, 20, 10, 180], '7': [40, 0, 0, 20], '9(3)': [50, 0, 2, 30], '4': [400, 20, 10, 170], '8': [40, 0, 0, 20], '9(4)': [50, 0, 2, 30],
        '1': [70, 2, 2, 40], '5': [25, 0, 0, 15], '9(1)': [30, 0, 0, 15], '2': [65, 2, 2, 40], '6': [25, 0, 0, 15], '9(2)': [30, 0, 0, 15]});
    },
    async guia_un_sentido() {
      await nueva();
      await nombrar('T con calle de un solo sentido');
      await elegir('acceso', 'S');
      await boton('Eliminar acceso');
      await elegir('carril', 'N', 'out', 0);
      await boton('Eliminar');
      await elegir('acceso', 'N');
      await boton('+ Mixto');
      await movimientos('N', 0, '5');
      await movimientos('N', 1, '9(1)');
      await volumenes({'3': [420, 15, 10, 180], '4': [400, 15, 10, 170], '5': [160, 4, 2, 70], '9(1)': [150, 4, 2, 70]});
    },
    async guia_derecha_canalizada() {
      await nueva();
      await nombrar('Derecha canalizada');
      await elegir('acceso', 'S');
      await boton('+ Derecha canalizada');
      await campo('Radio del canal de la derecha', 25);
      await campo('Lugar del cruce en la curva', 0.4);
      await elegir('cebra', 'S');
      await campo('Ancho', 4);
      await volumenes({'1': [150, 6, 2, 70], '2': [160, 6, 2, 70], '9(2)': [240, 6, 4, 90], '3': [180, 6, 4, 80], '4': [170, 6, 4, 80]});
    },
    async guia_ciclorutas() {
      await nueva();
      await nombrar('Ciclorutas');
      for (const a of ['O', 'E']) {
        await elegir('acceso', a);
        await casilla('Cicloruta de doble sentido por el separador');
        await elegir('cebra', a);
        await campo('Ancho', 4);
        await campo('Retranqueo', 3.5);
        await casilla('Cruzar por mitades');
      }
      await elegir('acceso', 'N');
      await casilla('Cicloruta junto al andén de la entrada');
      await elegir('acceso', 'S');
      await casilla('Cicloruta junto al andén de la salida');
      await elegir('cebra', 'O');
      await casilla('Cicloruta de doble sentido junto a la cebra');
      await lista('Lado de la cicloruta', 'Hacia la línea de parada');
      await casilla('Semáforo propio para las bicicletas');
      await volumenes({'1': [120, 4, 2, 60], '2': [130, 4, 2, 60], '3': [220, 6, 4, 90], '4': [210, 6, 4, 90]});
      await pestana('Volúmenes');
      for (const n of [0, 1]) await hacer(async () => { await p.fill(`#bici-${n}-0`, '180'); await p.press(`#bici-${n}-0`, 'Tab'); });
      await pestana('Elementos');
    },
    async guia_brt_y_lateral() {
      await nueva();
      await nombrar('BRT y calzada lateral');
      for (const a of ['N', 'S']) {
        await elegir('acceso', a);
        await hacer(() => p.locator('#inspector .fila', {hasText: 'Agregar carril de entrada'}).getByRole('button', {name: '+ BRT'}).click());
        await elegir('acceso', a);
        await hacer(() => p.locator('#inspector .fila', {hasText: 'Agregar carril de salida'}).getByRole('button', {name: '+ BRT'}).click());
        for (const sentido of ['entrada', 'salida']) {
          await elegir('acceso', a);
          await hacer(() => p.locator('#inspector .fila', {hasText: `Agregar carril de ${sentido}`}).getByRole('button', {name: '+ Mixto'}).click());
        }
      }
      for (const [a, directo, izquierda, derecha] of [['N', '1', '5', '9(1)'], ['S', '2', '6', '9(2)']]) {
        await movimientos(a, 1, izquierda, directo);
        await movimientos(a, 2, directo, derecha);
        for (const sentido of ['in', 'out']) {
          await elegir('carril', a, sentido, 2);
          await campo('Separador antes del carril', 2);
        }
      }
      await volumenes({'1': [380, 0, 8, 150], '2': [390, 0, 8, 150], '3': [140, 4, 2, 60], '4': [130, 4, 2, 60]});
      await pestana('Volúmenes');
      for (const n of [0, 1]) await hacer(async () => { await p.fill(`#brt-${n}-0`, '40'); await p.press(`#brt-${n}-0`, 'Tab'); });
      await pestana('Elementos');
    },
    // Con el ratón: girar todo el cruce, arrastrar un acceso, agregar otro con clic derecho y correr uno de lado.
    async guia_cruce_irregular() {
      await nueva();
      await nombrar('Cinco accesos en ángulo');
      await p.fill('#giro-todo', '20');
      await boton('Girar');
      await elegir('acceso', 'E');
      await p.selectOption('#paso-angulo', '5');
      await calculado();  // al llegar el resultado cambia el alto del dibujo, y el punto de llegada sería otro
      await p.click('#b-ajustar');
      await hacer(() => arrastrar("c => c.tipo === 'rumbo'", () => [Math.cos(5 * Math.PI / 180) * 34, -Math.sin(5 * Math.PI / 180) * 34]));
      await calculado();
      await p.click('#b-ajustar');
      await menu(Math.cos(60 * Math.PI / 180) * 34, -Math.sin(60 * Math.PI / 180) * 34, 'Agregar acceso a 60°');
      await elegir('acceso', 'N');
      await campo('Desplazamiento lateral', 2);
      await volumenes({'1': [180, 4, 2, 80], '2': [190, 4, 2, 80], '3': [220, 6, 4, 90], '4': [210, 6, 4, 90]});
    },
    async guia_glorieta_cebras() {
      await nueva('Nueva glorieta, 2 carriles por sentido');
      await nombrar('Glorieta con avenida por el centro');
      await elegir('anillo');
      await campo('Radio de la isla central', 20);
      await lista('Semáforos', 'Solo en las cebras');
      await lista('Avenida por el centro', 'O-E');
      await elegir('cebra', 'N');
      await campo('Distancia al anillo', 22);
      await boton('Igualar en todos los accesos');
      for (const a of ['N', 'S', 'O', 'E']) { await elegir('cebra', a); await casilla('Cruzar por mitades'); }
      await volumenes({'1': [300, 10, 5, 120], '2': [300, 10, 5, 120], '3': [380, 12, 6, 150], '4': [370, 12, 6, 150]});
    },
  };

  // El panel de la guía: abrir, buscar, saltar, llegar desde el elemento elegido y abrir un ejemplo.
  async function probarPanel() {
    const visible = sel => p.locator(sel).isVisible(), secciones = () => p.locator('#guia-texto > section:visible').count();
    const arriba = id => p.evaluate(id => Math.abs(document.getElementById(id).getBoundingClientRect().top - document.querySelector('.guia-cuerpo').getBoundingClientRect().top), id);
    await nueva();
    await p.click('#b-guia');
    assert(await visible('#guia'));
    assert(await visible('#plano'), 'la guía no debe tapar el dibujo');
    assert(await p.evaluate(() => [...document.querySelectorAll('#guia-texto img')].length >= 10));
    const todas = await secciones();
    await p.fill('#guia-buscar', 'retranqueo');
    assert(await secciones() > 1 && await secciones() < todas);
    await p.fill('#guia-buscar', 'palabrainexistente');
    assert(await visible('#guia-nada'));
    await p.fill('#guia-buscar', '');
    assert.strictEqual(await secciones(), todas);
    await p.click('#guia-texto .indice >> text="Derecha canalizada"');
    assert(await arriba('guia-derecha-canalizada') < 30);
    await elegir('cebra', 'N');
    await p.click('#b-guia-elemento');
    assert(await arriba('guia-cebra') < 30);
    await p.screenshot({path: path.join(SALIDA, 'guia_abierta.png')});
    await hacer(() => p.click('[data-guia-abrir=guia_un_sentido]'));
    assert.strictEqual((await cruce()).accesses.length, 3);
    assert(await visible('#guia'));
    await calculado();
    await p.screenshot({path: path.join(SALIDA, 'guia_ejemplo.png')});
    await hacer(() => p.click('#b-deshacer'));
    assert.strictEqual((await cruce()).accesses.length, 4);
    await hacer(() => p.click('#b-rehacer'));
    await p.setViewportSize({width: 390, height: 800});
    await p.screenshot({path: path.join(SALIDA, 'guia_celular.png')});
    await p.click('#guia-cerrar');
    assert(!await visible('#guia'));
    await p.setViewportSize({width: 1500, height: 950});
  }

  await p.click('[data-ir=complejo]');
  await calculado();
  if (ESCRIBIR) fs.mkdirSync(FIGURAS, {recursive: true});
  const pedidos = process.argv.slice(3);
  if (!pedidos.length || pedidos.includes('panel')) await probarPanel();
  for (const [nombre, armar] of Object.entries(EJEMPLOS)) {
    if (pedidos.length && !pedidos.includes(nombre)) continue;
    await armar();
    await elegir('acceso', (await cruce()).accesses[0].id);
    await calculado();
    const r = await p.evaluate(() => ({error: res.error, ciclo: res.planes[0]?.ciclo, fases: res.planes[0]?.fases, nivel: res.planes[0]?.nivel, x: res.planes[0]?.saturacion, incumple: res.planes[0]?.incumple, avisos: est.huerfanos.length,
      malos: res.planes[0]?.hallazgos.filas.filter(f => f[0] === 'No cumple').map(f => f.slice(1, 4).join(' | ')), grupos: res.entretiempos?.columnas}));
    console.log(nombre, JSON.stringify(r));
    assert(!r.error && r.ciclo, nombre);
    assert.strictEqual(r.avisos, 0);
    await figura(nombre);
    if (ESCRIBIR && nombre === 'guia_avenida_y_calle') {  // la pantalla, con sus zonas numeradas
      await p.evaluate(() => ['header', '#p-datos', '#inspector', '#resumen', '#p-resultados', '#plano'].forEach((s, i) => {
        const r = document.querySelector(s).getBoundingClientRect(), m = document.createElement('b');
        m.className = 'marca-guia';
        m.textContent = i + 1;
        m.style.cssText = `position:fixed;z-index:99;left:${r.right - 46}px;top:${r.top + Math.min(r.height / 2, 60) - 17}px;width:34px;height:34px;border-radius:50%;background:#7a1fa2;color:#fff;font-size:20px;line-height:36px;text-align:center`;
        document.body.append(m);
      }));
      await p.waitForFunction(() => document.getElementById('nota').hidden, null, {timeout: 9000});
      await p.screenshot({path: path.join(FIGURAS, 'pantalla.jpg'), type: 'jpeg', quality: 78, scale: 'css'});
      await p.evaluate(() => document.querySelectorAll('.marca-guia').forEach(m => m.remove()));
    }
    const doc = JSON.parse(await p.evaluate(() => pedir('documento')));
    doc.intersections[0].conflicts = [];
    const archivo = path.join(RAIZ, 'data/v2', `${nombre}.json`);
    if (ESCRIBIR) fs.writeFileSync(archivo, JSON.stringify(doc, null, 1) + '\n');
    else assert.deepStrictEqual(doc, JSON.parse(fs.readFileSync(archivo, 'utf8')), nombre);
  }
  assert.deepStrictEqual(errores, []);
  assert.deepStrictEqual(red, []);
  await navegador.close();
  console.log('Ejemplos de la guía: correctos');
})().catch(e => { console.error(e); process.exit(1); });
