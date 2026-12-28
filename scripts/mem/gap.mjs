// JavaScript and TypeScript: a gap after every `await` in the traced files. Used by mem_test.py.
import module, { createRequire } from "node:module";
import { AsyncLocalStorage } from "node:async_hooks";
import { readFileSync } from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";
const acorn = createRequire(import.meta.url)("internal/deps/acorn/acorn/dist/acorn");
const { GAP_MODE: mode, GAP_TRACE: trace, GAP_AT: at, GAP_BLOCK: block } = process.env;
const who = new AsyncLocalStorage(), steps = [], me = process.argv[2];
let n = 0, hit = false, late = false, where = "", letIn = null;

globalThis.__gap = async (value, spot, code) => {
  let out, bad = false;
  try { out = await value; } catch (e) { bad = true; out = e; }
  const w = who.getStore();
  if (w) steps.push({ who: w, kind: "run", text: code, more: spot });
  if (w === "A" && mode === "pause" && n++ === +at) {
    hit = true; where = `${spot}  ${code}`; steps.push({ who: "tool", kind: "pause", text: "Worker A is stopped here, just after this await" });
    late = await letIn(); steps.push({ who: "tool", kind: "go", text: "Worker A goes on" + (late ? ", because the other has to wait for it" : "") });
  }
  if (bad) throw out;
  return out;
};
const wrap = (src, file, shown = src) => {
  let tree; const opt = { ecmaVersion: "latest", allowAwaitOutsideFunction: true, allowReturnOutsideFunction: true, allowHashBang: true, locations: true };
  try { tree = acorn.parse(src, { ...opt, sourceType: "module" }); } catch { try { tree = acorn.parse(src, { ...opt, sourceType: "script" }); } catch { return src; } }
  const cuts = [], walk = x => {
    if (!x || typeof x !== "object") return;
    if (Array.isArray(x)) return x.forEach(walk);
    if (x.type === "AwaitExpression") {
      const line = shown.split("\n")[x.loc.start.line - 1].trim().slice(0, 120);
      cuts.push([x.argument.start, "globalThis.__gap("], [x.argument.end, `, ${JSON.stringify(`${path.basename(file)}:${x.loc.start.line}`)}, ${JSON.stringify(line)})`]);
    }
    for (const k in x) if (k !== "loc" && k !== "type") walk(x[k]);
  };
  walk(tree); cuts.sort((p, q) => q[0] - p[0] || (q[1][0] === "," ? -1 : 1));
  for (const [i, s] of cuts) src = src.slice(0, i) + s + src.slice(i);
  return src;
};
module.registerHooks({ load(url, ctx, next) {
  const r = next(url, ctx), file = url.startsWith("file:") ? fileURLToPath(url) : "";
  if (!file || !file.includes(trace) || /[\\/]node_modules[\\/]/.test(file.slice(file.indexOf(trace))) || !/module|commonjs/.test(r.format ?? "") ) return r;
  let src = String(r.source ?? readFileSync(file, "utf8")), shown = src, format = r.format;
  if (/typescript/.test(format)) { src = module.stripTypeScriptTypes(src); format = format.replace("-typescript", ""); }
  return { ...r, format, source: wrap(src, file, shown), shortCircuit: true };
} });
const s = await import(pathToFileURL(me).href), world = await s.setup();
const act = async name => who.run(name, async () => {
  let r; try { const v = await (name === "A" ? s.a : s.b ?? s.a)(world); r = ["ok", v === undefined ? "" : String(v)]; } catch (e) { r = ["raised", String(e?.message ?? e)]; }
  steps.push({ who: name, kind: "end", text: r.filter(Boolean).join(": ") }); return r;
});
const res = {};
if (mode === "pause") {
  let b; letIn = async () => { b = act("B"); return "late" === await Promise.race([b, new Promise(r => setTimeout(r, block * 1000, "late"))]); };
  res.A = await act("A"); if (b) res.B = await b;
} else for (const x of mode.split(" then ")) res[x] = await act(x);
const state = await s.observe(world);
process.stdout.write("\nGAP " + JSON.stringify({ hit, late, where, steps: steps.slice(-60), outcome: JSON.stringify({ A: res.A, B: res.B, state: typeof state === "string" ? state : JSON.stringify(state) }) }) + "\n", () => process.exit(0));
