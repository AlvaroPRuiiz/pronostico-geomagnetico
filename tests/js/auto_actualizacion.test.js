// Prueba del refresco automático con reloj y red simulados: node tests/js/auto_actualizacion.test.js
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const codigo = fs.readFileSync(__dirname + "/../../src/pronostico_geomagnetico/web_assets/monitor.js", "utf8");
const HORA = 3600e3;
let ahora = Date.UTC(2026, 10, 30, 11, 59, 0), pendientes = [], llamadas = [], respuestas = [];
const ocupado = { disabled: true };
const nodo = () => new Proxy(function () {}, {
  get: (t, k) => k === "disabled" || k === "hidden" ? t[k] || false : k === Symbol.toPrimitive ? () => "" : k === "children" || k === "dataset" || k === "style" ? nodo() : (k in t ? t[k] : nodo()),
  set: (t, k, v) => { t[k] = v; return true; }, apply: () => nodo()
});
const contexto = {
  document: { getElementById: nodo, createElement: nodo, addEventListener: () => {}, hidden: false, querySelectorAll: () => [] },
  window: {}, Node: function () {}, console, Date: class extends Date { static now() { return ahora; } },
  Intl, Math, Number, Promise, JSON, URLSearchParams, encodeURIComponent, Option: function () {},
  setInterval: () => 0, clearTimeout: id => { pendientes = pendientes.filter(p => p.id !== id); },
  setTimeout: (f, ms) => { const id = pendientes.length + Math.random(); pendientes.push({ id, f, en: ahora + ms }); return id; },
  fetch: async (url, opcion = {}) => {
    llamadas.push((opcion.method || "GET") + " " + url);
    const cuerpo = url.startsWith("/api/pronostico") ? (respuestas.shift() || { estado: "emitido", objetivo_inicio: "2026-11-30T12:00:00Z" })
      : { filas: [], metricas: {}, emisiones: [] };
    return { ok: true, status: 200, json: async () => cuerpo };
  }
};
vm.createContext(contexto);
try { vm.runInContext(codigo, contexto); } catch (e) { console.error("script:", e.message); }
const emisiones = () => llamadas.filter(l => l.startsWith("POST /api/pronostico")).length;
const avanzar = async hasta => {
  for (;;) {
    pendientes.sort((a, b) => a.en - b.en);
    const p = pendientes[0];
    if (!p || p.en > hasta) break;
    pendientes.shift(); ahora = Math.max(ahora, p.en); p.f();
    for (let i = 0; i < 20; i++) await Promise.resolve();
    await new Promise(r => setImmediate(r));
  }
  ahora = hasta;
};
(async () => {
  await new Promise(r => setImmediate(r));
  assert.strictEqual(emisiones(), 1, "calcula al abrir la página");
  await avanzar(Date.UTC(2026, 10, 30, 12, 2, 0));
  assert.strictEqual(emisiones(), 2, "calcula 90 s después del cierre del bloque de las 12:00");
  respuestas.push({ estado: "sin_pronostico", motivo: "fuente_no_disponible" }, { estado: "sin_pronostico" });
  await avanzar(Date.UTC(2026, 10, 30, 15, 6, 0));
  assert.strictEqual(emisiones(), 5, "tras el cierre de las 15:00 reintenta cada 2 min hasta que hay datos");
  await avanzar(Date.UTC(2026, 10, 30, 17, 0, 0));
  assert.strictEqual(emisiones(), 5, "no consulta fuera de los cierres");
  // Consulta en curso cuando salta el temporizador: el ciclo debe reprogramarse, no cortarse.
  const antes = emisiones();
  contexto.document.getElementById = id => id === "actualizar" ? ocupado : nodo();
  pendientes.length = 0;
  await avanzar(ahora + 1);
  vm.runInContext("programarAutomatico()", contexto);
  await avanzar(ahora + HORA * 3 + 200e3);
  assert.strictEqual(emisiones(), antes, "con el botón ocupado no emite");
  assert.ok(pendientes.length > 0, "pero deja programado el siguiente intento");

  // Selector de modelo: un temporizador automático nunca emite con el mixto.
  vm.runInContext("modeloElegido = 'kp_viento_solar'; revisionModelo += 1; consultaPendiente = false", contexto);
  contexto.document.getElementById = nodo;
  const antesMixto = emisiones();
  vm.runInContext("programarAutomatico()", contexto);
  await avanzar(ahora + HORA * 3 + 200e3);
  assert.strictEqual(emisiones(), antesMixto, "con el mixto elegido el temporizador automático no emite");
  assert.ok(pendientes.length > 0, "y mantiene programado el siguiente ciclo");

  // Consulta en curso: el automático sin cambio de modelo no encadena otra emisión.
  contexto.document.getElementById = id => id === "actualizar" ? ocupado : nodo();
  vm.runInContext("modeloElegido = 'gradient_boosting'; modeloEnCurso = 'gradient_boosting'; consultaPendiente = false", contexto);
  vm.runInContext("pronosticar(true)", contexto);
  await new Promise(r => setImmediate(r));
  assert.strictEqual(vm.runInContext("consultaPendiente", contexto), false,
    "el temporizador automático con el mismo modelo no marca consulta pendiente");

  // Cambio de modelo durante la consulta: se marca y se relanza con el modelo nuevo.
  // (Consulta mixta manual en curso; la persona vuelve a clase y salta el temporizador.)
  vm.runInContext("modeloElegido = 'gradient_boosting'; modeloEnCurso = 'kp_viento_solar'; consultaPendiente = false", contexto);
  vm.runInContext("pronosticar(true)", contexto);
  await new Promise(r => setImmediate(r));
  assert.strictEqual(vm.runInContext("consultaPendiente", contexto), true,
    "cambiar el modelo durante la consulta marca el relanzamiento");
  const antesCambio = emisiones();
  contexto.document.getElementById = nodo;
  vm.runInContext("modeloEnCurso = null; consultaPendiente = false; modeloElegido = 'kp_viento_solar'; pronosticar(false)", contexto);
  for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r));
  assert.strictEqual(emisiones(), antesCambio + 1, "el relanzamiento emite una vez con el modelo elegido");
  assert.ok(llamadas.some(l => l === "POST /api/pronostico?modelo=kp_viento_solar"), "y pide el modelo mixto");
  console.log("ok");
})().catch(e => { console.error(e); process.exit(1); });
