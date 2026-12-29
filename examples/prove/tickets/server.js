// A tiny ticket desk in JavaScript and Redis. Free seats are the key "seats", tickets sold the key "sold".
const http = require("http"), net = require("net");
const routes = {}, app = { post: (path, fn) => { routes["POST " + path] = fn; } };
function client() {
  const c = net.connect(process.env.REDIS_PORT, "127.0.0.1"), wait = []; let buf = "";
  c.on("data", d => { buf += d; let i; while ((i = buf.indexOf("\r\n")) >= 0) { const l = buf.slice(0, i); buf = buf.slice(i + 2); if (l[0] !== "$" || l === "$-1") wait.shift()(l.replace(/^[:+]/, "")); } });
  const ask = q => new Promise(r => { wait.push(r); c.write(q + "\r\n"); });
  return { get: k => ask("GET " + k), set: (k, v) => ask("SET " + k + " " + v), decr: k => ask("DECR " + k), incr: k => ask("INCR " + k), eval: s => ask('EVAL "' + s + '" 0') };
}
const redis = client();

app.post("/book", async () => {
  const left = Number(await redis.get("seats"));
  if (left <= 0) return "sold out";
  await redis.set("seats", left - 1);
  await redis.incr("sold");
  return "booked";
});

http.createServer(async (req, res) => {
  const fn = routes[req.method + " " + req.url];
  res.end(fn ? await fn() : "ready");
}).listen(process.env.APP_PORT, "127.0.0.1");
