// Prueba del inicio por defecto del panel de evaluación: node tests/js/periodo_reciente.test.js
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const codigo = fs.readFileSync(__dirname + "/../../src/pronostico_geomagnetico/web_assets/monitor.js", "utf8");
const falso = () => new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? () => "" : (k in t ? t[k] : falso()), set: (t, k, v) => { t[k] = v; return true; }, apply: () => falso()
});
const contexto = {
  document: { getElementById: falso, createElement: falso, addEventListener: () => {}, hidden: false, querySelectorAll: () => [] },
  window: {}, Node: function () {}, console, Intl, Math, Number, Promise, JSON, AbortController, URLSearchParams,
  encodeURIComponent, Option: function () {}, setInterval: () => 0, clearTimeout: () => {}, setTimeout: () => 0,
  fetch: async () => ({ ok: true, status: 200, json: async () => ({}) })
};
vm.createContext(contexto);
try { vm.runInContext(codigo, contexto); } catch (e) { /* el arranque usa nodos simulados */ }
contexto.p = { inicio: "2026-01-01", fin_exclusivo: "2026-10-01" };
assert.strictEqual(vm.runInContext("inicioReciente(p, 7)", contexto), "2026-09-24");
assert.strictEqual(vm.runInContext("inicioReciente(p, 3)", contexto), "2026-09-28");
contexto.q = { inicio: "2026-09-29", fin_exclusivo: "2026-10-01" };
assert.strictEqual(vm.runInContext("inicioReciente(q, 7)", contexto), "2026-09-29");
console.log("ok");
