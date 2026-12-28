#!/usr/bin/env python3
"""Try every gap in a program written in ANY language, at the wire between it and its database.

A program changes shared data by talking to a server: Postgres, MySQL, Redis, a broker, an HTTP
API. This tool stands on that connection. It never reads the messages, so it needs no driver.

    python wire_test.py --to 127.0.0.1:5432 \\
        --setup   "psql -p $PORT -f fresh.sql" \\
        --a       "node transfer.js" \\
        --b       "node transfer.js" \\
        --observe "psql -p $PORT -Atc 'select sum(n) from t'"

Every command gets the port to connect to in $PORT (host 127.0.0.1). For each trip that A makes
to the server, it tries:
  pause   hold A's message, run B from start to end, then let A go on
  kill    kill A before its message is delivered, then run A again (--recover to change that)
  lost    deliver the message, kill A before it hears the reply, then run A again

Default rule. pause: good when the outcome equals A-then-B or B-then-A. kill and lost: good when
it equals one clean run. The outcome is what `observe` prints, plus, for pause, whether A and B
succeeded and what they printed (--ignore-output leaves that out).

  --mode pause,kill,lost   choose the tests (default: all)
  --only pause:7           replay one gap        --good REGEX  your own rule for the outcome
  --block 2                seconds before B counts as waiting for A
  --json                   machine-readable result

Exit code 0: no leads. 1: leads. 2: nothing was tested.

Use a local, throwaway server only: setup runs before every single try. It sees gaps between
round trips, not inside the program or inside one database call. If the program opens several
connections at once, trips are numbered in arrival order, so repeat a lead before you trust it.
Needs Linux, macOS or WSL. A lead still needs the kill questions in find.md.
"""
import argparse, json, os, re, signal, socket, subprocess, sys, threading

class Wire:
    """A relay that counts A's trips and calls at(k, stage) before delivery and before the reply."""
    def __init__(self, target, at):
        self.target, self.at, self.trips, self.lock, self.socks = target, at, 0, threading.Lock(), []
        self.srv = socket.create_server(("127.0.0.1", 0)); self.port = self.srv.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()
    def _accept(self):
        while True:
            try: c, _ = self.srv.accept()
            except OSError: return
            try: s = socket.create_connection(self.target)
            except OSError: c.close(); continue
            for x in (c, s): x.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.socks += [c, s]; st = {"asking": False, "trip": None}
            threading.Thread(target=self._up, args=(c, s, st), daemon=True).start()
            threading.Thread(target=self._down, args=(s, c, st), daemon=True).start()
    def _up(self, c, s, st):
        try:
            while True:
                data = c.recv(65536)
                if not data: break
                if not st["asking"]:
                    with self.lock: k = self.trips; self.trips += 1
                    st["asking"], st["trip"] = True, k
                    if not self.at(k, "before"): return
                s.sendall(data)
        except OSError: pass
        finally: self._shut(s)
    def _down(self, s, c, st):
        try:
            while True:
                data = s.recv(65536)
                if not data: break
                if st["asking"]:
                    st["asking"] = False
                    if not self.at(st["trip"], "after"): return
                c.sendall(data)
        except OSError: pass
        finally: self._shut(c)
    def _shut(self, x):
        try: x.shutdown(socket.SHUT_WR)
        except OSError: pass
    def close(self):
        for x in [self.srv, *self.socks]:
            try: x.close()
            except OSError: pass

def start(cmd, port):
    return subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env={**os.environ, "PORT": str(port)}, start_new_session=True)
def kill(p):
    try: os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError: pass
def finish(p, limit):
    try: out, err = p.communicate(timeout=limit)
    except subprocess.TimeoutExpired: kill(p); p.communicate(); return ["STUCK", ""], ""
    return ["ok" if p.returncode == 0 else f"exit {p.returncode}", out.strip()], err

class Runner:
    def __init__(self, o):
        self.o, (h, _, p) = o, o.to.rpartition(":"); self.target = (h or "127.0.0.1", int(p))
        self.relay = Wire(self.target, lambda k, s: True)      # plain relay, so every command sees 127.0.0.1
    def run(self, cmd, must=False):
        res, err = finish(start(cmd, self.relay.port), self.o.limit)
        if must and res[0] != "ok": print(f"This command failed on its own, so nothing can be tested:\n  {cmd}\n{err or res}", file=sys.stderr); sys.exit(2)
        return res
    def see(self): return self.run(self.o.observe, True)[1]
    def outcome(self, a, b):
        o = {"state": self.see()}
        if not self.o.ignore_output: o.update(A=a, B=b)
        return json.dumps(o, sort_keys=True)
    def normal(self, mode):
        good, o = {}, self.o
        for cmd in dict.fromkeys((o.a, o.b) if mode == "pause" else (o.a,)): self.run(o.setup, True); self.run(cmd, True)   # each must work alone
        if mode == "pause":
            for name in ("A then B", "B then A"):
                self.run(o.setup, True)
                if name[0] == "A": a = self.run(o.a); b = self.run(o.b)
                else: b = self.run(o.b); a = self.run(o.a)
                k = self.outcome(a, b); good[k] = f"{good[k]}, {name}" if k in good else name
        else:
            self.run(o.setup, True); self.run(o.a, True); good[json.dumps({"state": self.see()})] = "one clean run"
        return good
    def one(self, mode, k):
        """Returns (was the gap reached, outcome, did B wait)."""
        o = self.o; self.run(o.setup, True); hit, ready, begun = threading.Event(), threading.Event(), threading.Event(); box = {"late": False}
        def at(n, stage):
            if n != k or stage != ("after" if mode == "lost" else "before"): return True
            hit.set(); ready.wait(o.limit)
            if mode != "pause": kill(box["A"]); return False
            box["B"] = start(o.b, self.relay.port); done = threading.Event()
            def drain(): box["resB"] = finish(box["B"], 2 * o.limit)[0]; done.set()
            box["reader"] = threading.Thread(target=drain, daemon=True); box["reader"].start()
            box["late"] = not done.wait(o.block); begun.set()
            return True
        w = Wire(self.target, at); box["A"] = start(o.a, w.port); ready.set()
        a, _ = finish(box["A"], o.limit)
        if not hit.is_set(): w.close(); return False, None, False
        if mode == "pause": begun.wait(o.limit); box["reader"].join(2 * o.limit); out = self.outcome(a, box["resB"]); w.close()
        else: w.close(); self.run(o.recover or o.a); out = json.dumps({"state": self.see()})
        return True, out, box["late"]
    def test(self, mode, only=None):
        good, k = self.normal(mode), only or 0; r = dict(mode=mode, normal=good, leads=[], tried=0, waited=0)
        while k < (self.o.max if only is None else only + 1):
            hit, out, late = self.one(mode, k)
            if not hit: break
            r["tried"] += 1; r["waited"] += late
            if not (re.search(self.o.good, out) if self.o.good else out in good): r["leads"].append([k, out])
            k += 1
        return r

SAYS = {"pause": "B let in", "kill": "killed before delivery, then run again", "lost": "killed before the reply, then run again"}
def text(r):
    L = [f"{r['mode']} ({SAYS[r['mode']]}): {r['tried']} trips tried, {len(r['leads'])} gave a bad outcome" + (f", B had to wait {r['waited']} times" if r["waited"] else "")]
    L += [f"  normal  {n}: {k}" for k, n in r["normal"].items()]; by = {}
    for k, out in r["leads"]: by.setdefault(out, []).append(k)
    for out, ks in by.items(): L += [f"  LEAD    {out}", f"          at trip {', '.join(map(str, ks))}. Replay: --only {r['mode']}:{ks[0]}"]
    if not r["tried"]: L.append("  NOTHING WAS TESTED: A never talked to the server through $PORT.")
    return "\n".join(L)

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a = p.add_argument
    for n in ("to", "setup", "a", "observe"): a("--" + n, required=True)
    a("--b"); a("--recover"); a("--mode", default="pause,kill,lost"); a("--only"); a("--good"); a("--json", action="store_true")
    a("--ignore-output", action="store_true"); a("--block", type=float, default=2); a("--limit", type=float, default=60); a("--max", type=int, default=200)
    o = p.parse_args(); o.b = o.b or o.a; R = Runner(o); only = None; modes = o.mode.split(",")
    if o.only: m, _, k = o.only.partition(":"); modes, only = [m], int(k)
    res = [R.test(m, only) for m in modes]
    print(json.dumps(res, indent=1) if o.json else "\n\n".join(map(text, res)))
    sys.exit(2 if not all(r["tried"] for r in res) else 1 if any(r["leads"] for r in res) else 0)

if __name__ == "__main__": main()
