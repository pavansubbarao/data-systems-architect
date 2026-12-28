// Sells one item the unsafe way: reads the stock, takes one, writes it back
const net = require("net"), c = net.connect(process.env.PORT, "127.0.0.1"), wait = [];
c.on("data", d => wait.shift()(d.toString()));
const ask = q => new Promise(r => { wait.push(r); c.write(q + "\r\n"); });
(async () => { const n = +(await ask("GET stock")).split("\r\n")[1]; await ask("SET stock " + (n - 1)); console.log("sold"); c.end(); })();
