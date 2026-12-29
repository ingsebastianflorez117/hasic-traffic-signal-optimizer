'use strict';
// Antes de eliminar un carril o un acceso, o de cambiar su tipo, muestra qué movimientos y volúmenes
// quedan sin carril y pregunta qué hacer con ellos. Todo se aplica en un solo paso de Deshacer.
const CON_IMPACTO = ['quitar_carril', 'quitar_acceso', 'tipo_carril', 'sentido_carril', 'movimiento'];
const NOMBRE_USUARIO = {vehicle: 'Vehículos', brt: 'BRT', bici: 'Bicicletas'};
const TITULO_IMPACTO = {
  quitar_carril: ([a, s, i]) => `Eliminar el carril de ${SENTIDO[s]} ${a}${i + 1}`,
  quitar_acceso: ([a]) => `Eliminar el acceso ${nombreAcceso(a)}`,
  tipo_carril: ([a, s, i]) => `Cambiar el tipo del carril de ${SENTIDO[s]} ${a}${i + 1}`,
  sentido_carril: ([a, s, i]) => `Invertir el sentido del carril ${a}${i + 1}`,
  movimiento: ([a, i, m]) => `Quitar el movimiento ${m} del carril ${a}${i + 1}`,
};

async function operarEditor(op) {
  if (!CON_IMPACTO.includes(op[0])) return cambiar('operar', ...op);
  let filas;
  try { filas = JSON.parse(await pedir('impacto', ...op)); } catch (e) { nota(e.message); return repintarPanel(); }
  if (!filas.length || (op[0] === 'movimiento' && !filas.some(f => f.opciones.length))) return cambiar('operar', ...op);
  return preguntar(TITULO_IMPACTO[op[0]](op.slice(1)), filas, op);
}
// Una lista o una casilla ya cambió en la página: vuelve a mostrar lo que dice el JSON.
function repintarPanel() { estructura = ''; pintarPanel(); return false; }

function preguntar(titulo, filas, op) {
  const caja = $('impacto'), porDecidir = filas.some(f => f.opciones.length);
  caja.innerHTML = `<form method="dialog"><h2 id="impacto-titulo">${esc(titulo)}</h2>
    <p>${porDecidir ? 'Estos movimientos pierden su carril. Elija qué hacer con cada uno y con su volumen.' : 'Estos son los movimientos asociados.'}</p>
    <div class="scroll"><table class="tabla"><thead><tr><th>Movimiento</th><th>Usuario</th><th>Por hora</th><th>Efecto</th><th>Qué hacer</th></tr></thead><tbody>${filas.map((f, i) =>
      `<tr><td>${esc(f.nombre)}</td><td>${NOMBRE_USUARIO[f.usuario]}</td><td>${f.volumen}</td><td>${esc(f.efecto)}</td><td>${f.opciones.length ? `<select data-fila="${i}" aria-label="Qué hacer con ${esc(f.nombre)}">${f.opciones.map(([v, t]) =>
        `<option value="${esc(v)}"${v === f.elegida ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select>` : ''}</td></tr>`).join('')}</tbody></table></div>
    <div class="fila"><button value="aplicar" class="principal">Aplicar y recalcular</button><button value="">Cancelar</button></div></form>`;
  caja.returnValue = '';
  caja.showModal();
  return new Promise(listo => {
    caja.onclose = async () => {
      if (caja.returnValue !== 'aplicar') return listo(repintarPanel());
      const decisiones = [...caja.querySelectorAll('[data-fila]')].map(e => {
        const f = filas[e.dataset.fila];
        return [f.acceso, f.usuario, f.movimiento, e.value];
      });
      listo(await cambiar('operar_con', JSON.stringify(decisiones), ...op));
    };
  });
}

// Volumen que ningún carril atiende: puede venir de un archivo o de haber quitado carriles en otra versión.
function avisosEditor() {
  const h = est.huerfanos;
  if (!h.length) return [];
  return [`<p class="mal">${h.length === 1 ? 'Un movimiento tiene' : `${h.length} movimientos tienen`} volumen y ningún carril que lo atienda: ${
    esc(h.map(([, , , nombre, v]) => `${nombre} (${v} por hora)`).join('; '))}. Esa demanda no entra en el cálculo. <button id="b-resolver">Resolver</button></p>`];
}
$('avisos').addEventListener('click', async e => {
  if (e.target.id === 'b-resolver') preguntar('Movimientos sin carril', JSON.parse(await pedir('impacto')), []);
});

// Entretiempos que cambiaron entre dos cálculos con los mismos grupos: [par, antes, ahora].
function entretiemposDistintos(a, b) {
  if (!a || !b || JSON.stringify([a.indice, a.columnas]) !== JSON.stringify([b.indice, b.columnas])) return [];
  return b.filas.flatMap((f, i) => f.map((v, j) => [`${b.indice[i]} a ${b.columnas[j]}`, a.filas[i][j], v]).filter(([, x, y]) => x !== y));
}
// Distancias al anillo que cambiaron, con los accesos que comparten el mismo cambio en un solo texto.
function distanciasDistintas(a = {}, b = {}) {
  const grupos = {};
  for (const [k, que] of [['cebra', 'cebra'], ['linea', 'línea de parada'], ['semaforos', 'semáforos']]) for (const x in b) {
    if (a[x] && a[x][k] !== null && b[x][k] !== null && a[x][k] !== b[x][k]) (grupos[`${que} de ${a[x][k]} a ${b[x][k]} m del anillo`] ??= []).push(x);
  }
  return Object.entries(grupos).map(([t, l]) => `${t} (${l.join(', ')})`);
}
// Hallazgos que aparecen o desaparecen. El valor de cada uno puede cambiar sin que cambie su resultado.
function hallazgosDistintos(a, b) {
  const clave = f => f.slice(0, 3).join(' | '), de = r => r?.planes?.[0]?.hallazgos.filas.filter(f => f[0] !== 'Cumple') ?? [];
  const antes = de(a), ahora = de(b), k0 = new Set(antes.map(clave)), k1 = new Set(ahora.map(clave));
  return {aparecen: ahora.filter(f => !k0.has(clave(f))), desaparecen: antes.filter(f => !k1.has(clave(f)))};
}
let ultimoDiagnostico = null;

// Línea con lo que cambió entre dos cálculos seguidos.
function compararResultados(antes, ahora) {
  const p = antes?.planes?.[0], q = ahora.planes?.[0];
  ultimoDiagnostico = null;
  if (!p || !q) return '';
  ultimoDiagnostico = hallazgosDistintos(antes, ahora);
  const ciclo = x => x.sin_semaforos ? 'sin semáforos' : x.ciclo;
  const suma = (x, i) => x.seguridad.reduce((s, f) => s + f[i], 0), con = !p.sin_semaforos && !q.sin_semaforos;
  const tz = con ? entretiemposDistintos(antes.entretiempos, ahora.entretiempos) : [];
  const mayor = tz.reduce((m, x) => Math.abs(x[2] - x[1]) > Math.abs((m?.[2] ?? 0) - (m?.[1] ?? 0)) ? x : m, null);
  const cruce = i => r => Object.values(r.peatonal).map(x => x[i]).join('/');
  const pares = [['Demanda BRT', antes.brt, ahora.brt], ['X', antes.cruces, ahora.cruces], ['M', antes.convergencias, ahora.convergencias],
    ['D', antes.divergencias, ahora.divergencias],
    ...(con ? [['amarillo total', suma(p, 0), suma(q, 0)], ['todo rojo total', suma(p, 1), suma(q, 1)], ['tiempo perdido', p.perdido, q.perdido]] : []),
    ['ciclo', ciclo(p), ciclo(q)], ['fases', p.fases, q.fases], ['saturación', p.saturacion, q.saturacion],
    ['demora', p.demora, q.demora], ['nivel', p.nivel, q.nivel], ['cruce peatonal (m)', cruce(0)(antes), cruce(0)(ahora)],
    ['verde mínimo peatonal', cruce(1)(antes), cruce(1)(ahora)], ['despeje peatonal', cruce(2)(antes), cruce(2)(ahora)],
    ['incumplimientos', p.incumple, q.incumple], ['advertencias', p.advierte, q.advierte]];
  const distintos = pares.filter(([, a, b]) => a !== b).map(([n, a, b]) => `${n} ${a} → ${b}`);
  if (mayor) distintos.unshift(`${tz.length} ${tz.length === 1 ? 'entretiempo distinto' : 'entretiempos distintos'} (${mayor[0]}: ${mayor[1]} → ${mayor[2]} s)`);
  const movio = distanciasDistintas(antes.distancias, ahora.distancias);
  return `Último cambio, alternativa recomendada: ${[...movio, ...distintos].join(', ') || 'recalculado, sin diferencias en el resumen'}.${
    movio.length && !tz.length && con ? ' Los entretiempos no cambian: rige el mínimo de amarillo más 1 s, o el redondeo al segundo.' : ''}`;
}
