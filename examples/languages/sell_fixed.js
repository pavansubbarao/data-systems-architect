// the fix: one step on the server
const net = require("net"), c = net.connect(process.env.PORT, "127.0.0.1");
c.write("DECR stock\r\n"); c.on("data", () => { console.log("sold"); c.end(); });
