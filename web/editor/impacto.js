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

// Línea con lo que cambió entre dos cálculos seguidos.
function compararResultados(antes, ahora) {
  const p = antes?.planes?.[0], q = ahora.planes?.[0];
  if (!p || !q) return '';
  const ciclo = x => x.sin_semaforos ? 'sin semáforos' : x.ciclo;
  const pares = [['Demanda BRT', antes.brt, ahora.brt], ['X', antes.cruces, ahora.cruces], ['M', antes.convergencias, ahora.convergencias],
    ['D', antes.divergencias, ahora.divergencias], ['ciclo', ciclo(p), ciclo(q)], ['fases', p.fases, q.fases], ['saturación', p.saturacion, q.saturacion],
    ['demora', p.demora, q.demora], ['nivel', p.nivel, q.nivel], ['incumplimientos', p.incumple, q.incumple]];
  const distintos = pares.filter(([, a, b]) => a !== b).map(([n, a, b]) => `${n} ${a} → ${b}`);
  return `Último cambio, alternativa recomendada: ${distintos.join(', ') || 'recalculado, sin diferencias en el resumen'}.`;
}
