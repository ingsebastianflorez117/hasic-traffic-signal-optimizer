'use strict';
// Dibujo del editor geométrico: selección, menú contextual y barra de herramientas. El SVG lo rehace
// app.js con las formas que Python obtiene del JSON; aquí nunca se modifica el SVG.
function elegirEnPlano(donde) {
  const isla = donde[0].startsWith('isla:');
  if (tab.datos !== (isla ? 'Islas' : 'Acceso') && (isla || tab.datos === 'Islas')) irAPestana(isla ? 'Islas' : 'Acceso');
  cambiar('seleccionar', ...donde).then(() => {
    $('panel').querySelector('.elegido')?.scrollIntoView({block: 'nearest'});
  });
}
function irAPestana(nombre) {
  document.querySelector(`#p-datos [data-tab="${nombre}"]`).click();
}

async function menuEditor(e, lista, boton) {
  const [x, y] = mundo(e), donde = JSON.parse(await pedir('bajo', x, y));
  const alternar = (t, ruta, activa) => lista.push(
    `<button data-alternar='${JSON.stringify(ruta)}' role="menuitemcheckbox" aria-checked="${activa}">${esc(t)}</button>`);
  if (donde?.[0].startsWith('isla:')) {
    const i = +donde[0].slice(5);
    lista.push(`<b>${esc(cruce().islands[i].id)}</b>`);
    boton('Girar 15°', ['girar_isla', i, 15]);
    boton('Eliminar', ['quitar_isla', i]);
    await cambiar('seleccionar', donde[0]);
    return;
  }
  if (donde) {
    const [a, s, i] = donde;
    await cambiar('seleccionar', ...donde);
    if (s) {
      const c = accesoActual().lanes.find(l => l.direction === s && l.index === i);
      lista.push(`<b>Carril de ${s === 'in' ? 'entrada' : 'salida'} ${a}${i + 1}</b>`);
      for (const [t, n] of Object.entries(TIPO_CARRIL)) boton(n, ['tipo_carril', a, s, i, t], c.type === t);
      if (s === 'in') {
        lista.push('<hr>');
        for (const [m, rotulo] of est.giros[a]) boton(rotulo, ['movimiento', a, i, m], c.movements.includes(m));
      }
      lista.push('<hr>');
      boton('Invertir sentido', ['sentido_carril', a, s, i]);
      boton('Quitar carril', ['quitar_carril', a, s, i]);
    }
    const lado = s ?? 'in';
    lista.push(`<b>Acceso ${a}</b>`);
    for (const [t, n] of Object.entries({mixed: 'mixto', brt: 'BRT', bici: 'bici'})) {
      boton(`Agregar carril ${n} de ${lado === 'in' ? 'entrada' : 'salida'}`, ['agregar_carril', a, lado, t]);
    }
    alternar('Cebra peatonal', rutaAcceso('crosswalk', 'enabled'), accesoActual().crosswalk.enabled);
    alternar('Isla separadora', rutaAcceso('splitter_island', 'enabled'), accesoActual().splitter_island.enabled);
    if (est.accesos.length > 1) boton('Quitar acceso', ['quitar_acceso', a]);
    return;
  }
  if (est.faltan.length) {
    const paso = est.ajustar ? 15 : 1;
    const angulo = (Math.round(Math.atan2(-y, x) * 180 / Math.PI / paso) * paso + 360) % 360;
    boton(`Agregar acceso a ${angulo}°`, ['agregar_acceso', angulo]);
  }
  for (const [f, n] of [['rectangular', 'isla'], ['triangular', 'isla triangular'], ['refugio', 'refugio peatonal'], ['separador', 'separador']]) {
    boton(`Agregar ${n}`, ['agregar_isla', x, y, f]);
  }
}

$('ajustar-angulo').onchange = e => cambiar('ajuste', e.target.checked);
