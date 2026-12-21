/* Programas: código de la gestión actual (carpeta PROGRAMAS) y código heredado */
const EXT_PROG = new Set(['c', 'h', 'asm', 's', 'inc', 'ino', 'cpp', 'py', 'm', 'slx', 'mdl', 'sql', 'bas', 'hex']);
const LENGUAJE = a => ({ c: 'C (PIC)', h: 'C (PIC)', asm: 'Ensamblador', s: 'Ensamblador', inc: 'Ensamblador', ino: 'Arduino', cpp: 'Arduino',
  py: 'Python', m: 'MATLAB', slx: 'Simulink', mdl: 'Simulink', sql: 'SQL', bas: 'Basic', hex: 'Archivo .hex' }[a.ext] || 'Otro');
let filtroLeng = 'Todos';
function grupoDe(a) {
  if (a.seccion !== 'DOCUMENTACION ANTERIOR') return `Gestión ${SITIO.version}`;
  return `Semestre ${a.ruta.split('/')[1]}`;
}
function pintar(lista) {
  const vis = lista.filter(a => filtroLeng === 'Todos' || LENGUAJE(a) === filtroLeng);
  const grupos = {};
  for (const a of vis) (grupos[grupoDe(a)] ||= []).push(a);
  const actual = `Gestión ${SITIO.version}`;
  const orden = [actual, ...Object.keys(grupos).filter(g => g !== actual).sort().reverse()];
  $('#programas').innerHTML = orden.map(g => {
    const items = grupos[g] || [];
    if (!items.length && g !== actual) return '';
    return `<div class="titulo-seccion"><div><h2>${escapar(g)}</h2><p>${items.length} archivo${items.length === 1 ? '' : 's'}</p></div></div>
      <div class="tarjeta lista-tarjeta" data-grupo>${items.length ? items.map(a => filaArchivo(a, { sub: `${LENGUAJE(a)} · ${a.ruta.split('/').slice(g === actual ? 0 : 2, -1).join(' / ') || 'raíz'}` })).join('')
        : '<p class="vacio">Todavía no hay programas de esta gestión. Súbelos a la carpeta <code>PROGRAMAS/</code> del repositorio y aparecerán aquí.</p>'}</div>`;
  }).join('');
}
indiceListo.then(() => {
  // .hex sólo si no hay un fuente con el mismo nombre al lado (se evita duplicar compilados)
  const lista = TODOS.filter(a => EXT_PROG.has(a.ext) && !(a.compilacion && a.ext !== 'hex') && !/\/(debug|build)\//i.test(a.ruta));
  const lenguajes = ['Todos', ...new Set(lista.map(LENGUAJE))];
  const pild = () => $('#pildorasProg').innerHTML = lenguajes.map(l => `<button class="pildora ${l === filtroLeng ? 'activa' : ''}" data-l="${escapar(l)}">${escapar(l)}</button>`).join('');
  pild();
  $('#pildorasProg').onclick = ev => { const b = ev.target.closest('[data-l]'); if (!b) return; filtroLeng = b.dataset.l; pild(); pintar(lista); };
  pintar(lista);
}).catch(() => { $('#programas').innerHTML = '<p class="vacio">No se pudo cargar el índice de archivos.</p>'; });
