// Tablero del lazo 101. El token vive solo en memoria: al recargar la página se pide de nuevo.
const API = "/api/v1";
let token = null, yo = null, timers = [];
const $ = (id) => document.getElementById(id);
const ESTADOS = { 0: ["REPOSO", "#6b7280"], 1: ["LISTO", "#0B3C7D"], 2: ["CONTROL", "#1d7a46"],
                  3: ["FALLA", "#b26b00"], 4: ["EMERGENCIA", "#b42318"] };

async function llamar(ruta, opciones = {}) {
  const r = await fetch(API + ruta, { ...opciones,
    headers: { ...(opciones.headers || {}), ...(token ? { Authorization: "Bearer " + token } : {}) } });
  if (r.status === 401) { cerrarSesion("La sesión venció o el token fue revocado."); throw new Error("401"); }
  const cuerpo = r.headers.get("content-type")?.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(cuerpo.detail ? JSON.stringify(cuerpo.detail) : r.status);
  return cuerpo;
}
const post = (ruta, datos) => llamar(ruta, { method: "POST", headers: { "Content-Type": "application/json" },
                                             body: JSON.stringify(datos) });

// ---------------------------------------------------------------- sesión
$("flogin").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  $("msg").textContent = "";
  const f = new URLSearchParams({ username: $("u").value, password: $("p").value });
  const r = await fetch(API + "/auth/token", { method: "POST", body: f });
  if (!r.ok) { $("msg").textContent = r.status === 429 ? "Demasiados intentos, espere un minuto." : "Usuario o contraseña incorrectos."; return; }
  token = (await r.json()).access_token;
  $("p").value = "";
  yo = await llamar("/yo");
  iniciar();
});
$("salir").addEventListener("click", async () => { try { await llamar("/auth/salir", { method: "POST" }); } catch (e) {} cerrarSesion(""); });

function cerrarSesion(texto) {
  token = null; yo = null; timers.forEach(clearInterval); timers = [];
  $("app").style.display = "none"; $("login").style.display = ""; $("salir").style.display = "none";
  $("quien").textContent = "sin sesión"; $("msg").textContent = texto;
}

function aplicarPermisos() {
  document.querySelectorAll("[data-perm]").forEach((b) => {
    const ok = yo.permisos.includes(b.dataset.perm);
    b.disabled = !ok;
    b.title = ok ? "" : `El rol ${yo.rol} no tiene el permiso ${b.dataset.perm}`;
  });
  document.querySelectorAll(".tarjeta").forEach((t) => {
    const bs = t.querySelectorAll("[data-perm]"), aviso = t.querySelector(".bloqueo");
    if (aviso) aviso.style.display = [...bs].every((b) => b.disabled) ? "block" : "none";
  });
  ["insp", "inmodo", "b0", "b1", "a1", "a2", "K1", "K2", "K3", "K4", "Kr"].forEach((id) => {
    const perm = id === "insp" ? "SP_ESCRIBIR" : id === "inmodo" ? "MODO_ESCRIBIR" : "GANANCIAS_ESCRIBIR";
    $(id).disabled = !yo.permisos.includes(perm);
  });
}

// ---------------------------------------------------------------- gráficas
const opciones = () => ({ animation: false, responsive: true, maintainAspectRatio: false, parsing: false,
  interaction: { mode: "index", intersect: false },
  plugins: { legend: { labels: { boxWidth: 14, font: { size: 11 } } }, tooltip: { callbacks: {
    title: (it) => new Date(it[0].parsed.x).toLocaleTimeString() } } },
  scales: { x: { type: "linear", ticks: { callback: (v) => new Date(v).toLocaleTimeString().slice(0, 8), maxTicksLimit: 6, font: { size: 10 } },
                 grid: { color: "#eef0f4" } },
            y: { grid: { color: "#eef0f4" }, ticks: { font: { size: 10 } } } } });
const gpos = new Chart($("gpos"), { type: "line", options: opciones(), data: { datasets: [
  { label: "PV posición (°)", data: [], borderColor: "#0B3C7D", borderWidth: 2, pointRadius: 0 },
  { label: "SP consigna (°)", data: [], borderColor: "#D9A21B", borderWidth: 2, borderDash: [6, 4], pointRadius: 0, stepped: true }] } });
const gmv = new Chart($("gmv"), { type: "line", options: opciones(),
  data: { datasets: [{ label: "MV (Hz)", data: [], borderColor: "#0B3C7D", borderWidth: 2, pointRadius: 0, stepped: true }] } });
gmv.options.plugins.legend.display = false;
gmv.options.scales.y.suggestedMin = -1300; gmv.options.scales.y.suggestedMax = 1300;

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const fmt = (v, d = 2) => (v === null || v === undefined ? "–" : Number(v).toFixed(d));

async function refrescarTelemetria() {
  const d = await llamar("/telemetria/planta/1?segundos=60");
  const m = d.muestras;
  const t = (s) => new Date(s.ts).getTime();
  gpos.data.datasets[0].data = m.map((s) => ({ x: t(s), y: s.pv }));
  gpos.data.datasets[1].data = m.map((s) => ({ x: t(s), y: s.sp }));
  gmv.data.datasets[0].data = m.map((s) => ({ x: t(s), y: s.mv }));
  gpos.update(); gmv.update();
  const u = m[m.length - 1];
  if (!u) return;
  $("pv").textContent = fmt(u.pv); $("sp").textContent = fmt(u.sp); $("mv").textContent = fmt(u.mv, 0); $("dv").textContent = fmt(u.dv);
  const [txt, col] = ESTADOS[u.estado] || ["?", "#6b7280"];
  $("estado").innerHTML = `<span class="ic" style="background:${col}"></span><span>${txt}</span>`;
}

async function refrescarAlarmas() {
  const d = await llamar("/alertas/activas?id_planta=1");
  const puede = yo.permisos.includes("ALARMA_RECONOCER");
  $("talarmas").innerHTML = d.alertas.length ? d.alertas.map((a) => `<tr>
      <td class="sev ${a.severidad}">${a.severidad}</td><td>${esc(a.variable)}</td><td>${esc(a.tipo)}</td>
      <td>${new Date(a.ts_activacion).toLocaleTimeString()}</td><td>${esc(a.mensaje)}</td>
      <td>${a.ts_reconocimiento ? "reconocida" : `<button class="acc sec" style="margin:0" ${puede ? "" : "disabled title='Su rol no puede reconocer alarmas'"} onclick="reconocer(${a.id_evento})">Reconocer</button>`}</td></tr>`).join("")
    : `<tr><td colspan="6">Sin alarmas activas</td></tr>`;
}
async function reconocer(id) { try { await post(`/alertas/${id}/reconocer`, {}); refrescarAlarmas(); } catch (e) { alert(e.message); } }

async function refrescarComandos() {
  const c = await llamar("/comandos?limite=6");
  $("tcmd").innerHTML = c.map((x) => `<tr><td>${x.id_comando}</td><td>${esc(x.usuario)}</td><td>${esc(x.descripcion)}</td><td>${esc(x.estado)}</td></tr>`).join("");
  if (c[0]) $("ultcmd").textContent = `#${c[0].id_comando} ${c[0].descripcion}: ${c[0].estado}${c[0].detalle ? " (" + c[0].detalle + ")" : ""}`;
  const r = await llamar("/red/estadistica?limite=1");
  if (r[0]) $("red").textContent = `Red Modbus (últimos 10 s): ${r[0].respuestas_ok}/${r[0].peticiones} respuestas, ` +
    `${r[0].errores_crc} con CRC malo, ${r[0].sin_respuesta} sin respuesta, latencia media ${r[0].latencia_ms_prom} ms`;
}
async function refrescarKpi() {
  const k = await llamar("/kpi/eficiencia-homeostatica?minutos=10&tol_deg=1");
  $("kpi").textContent = k.eficiencia_pct === null ? "–" : fmt(k.eficiencia_pct, 1);
}
async function cargarSintonia() {
  const s = await llamar("/sintonia/vigente");
  for (const ley of ["DZ", "LQR"]) if (s[ley]) for (const [n, v] of Object.entries(s[ley].parametros)) if ($(n)) $(n).value = Number(v.toPrecision(6));
}

// ---------------------------------------------------------------- mandos
const enviar = async (ruta, datos) => { try { const r = await post(ruta, datos); $("ultcmd").textContent = `#${r.id_comando} en cola…`; refrescarComandos(); }
                                        catch (e) { $("ultcmd").textContent = "Rechazado: " + e.message; } };
$("bsp").onclick = () => enviar("/planta/1/consigna", { sp_deg: parseFloat($("insp").value) });
$("bmodo").onclick = () => enviar("/planta/1/modo", { modo: $("inmodo").value });
document.querySelectorAll("[data-orden]").forEach((b) => (b.onclick = () => enviar("/planta/1/orden", { orden: b.dataset.orden })));
$("bdz").onclick = () => enviar("/planta/1/ganancias/dz", Object.fromEntries(["b0", "b1", "a1", "a2"].map((k) => [k, parseFloat($(k).value)])));
$("blqr").onclick = () => enviar("/planta/1/ganancias/lqr", Object.fromEntries(["K1", "K2", "K3", "K4", "Kr"].map((k) => [k, parseFloat($(k).value)])));

function iniciar() {
  $("login").style.display = "none"; $("app").style.display = ""; $("salir").style.display = "";
  $("quien").textContent = `${yo.usuario} · ${yo.rol}`;
  aplicarPermisos();
  const cada = (f, ms) => { f().catch(() => {}); timers.push(setInterval(() => f().catch(() => {}), ms)); };
  cada(refrescarTelemetria, 1000); cada(refrescarAlarmas, 3000); cada(refrescarComandos, 2000); cada(refrescarKpi, 10000);
  cargarSintonia().catch(() => {});
}
