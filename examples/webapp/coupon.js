// A small web app. The coupon list lives in this program's memory, not in the database.
const http = require("http"), net = require("net");
const db = net.connect(process.env.PORT, "127.0.0.1"), wait = [], used = new Set();
let buf = ""; db.on("data", d => { buf += d; let i; while ((i = buf.indexOf("\r\n")) >= 0) { wait.shift()(buf.slice(0, i)); buf = buf.slice(i + 2); } });
const ask = q => new Promise(r => { wait.push(r); db.write(q + "\r\n"); });
http.createServer(async (req, res) => {
  const [, action, code] = req.url.split("/");
  if (action === "redeem") {
    if (used.has(code)) return res.end("already used");
    if (process.env.FIXED) used.add(code);        // the fix: claim it before waiting
    await ask("EXISTS price");                       // any wait here lets another request in
    used.add(code);
    return res.end("discount given");
  }
  res.end("ready");
}).listen(process.env.APP_PORT, "127.0.0.1");
