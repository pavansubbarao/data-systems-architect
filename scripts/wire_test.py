#!/usr/bin/env python3
"""Try every gap in a program written in ANY language, at the wire between it and its database.

A program changes shared data by talking to a server: Postgres, MySQL, Redis, a broker, an HTTP
API. This tool stands on that connection. It never reads the messages, so it needs no driver.

    python wire_test.py --to 127.0.0.1:5432 \\
        --setup   "psql -p $PORT -f fresh.sql" \\
        --a       "node transfer.js" \\
        --observe "psql -p $PORT -Atc 'select sum(n) from t'"

Every command gets the port to connect to in $PORT (host 127.0.0.1). For each trip that A makes:
  pause   hold A's message, run B from start to end, then let A go on
  cross   hold A at one trip and B at another, let A finish, then B
  kill    kill A before its message is delivered, then run A again (--recover to change that)
  lost    deliver the message, kill A before it hears the reply, then run A again
  cut     break A's connection once, before the message arrives, and let A cope

  inside  stop the database inside one call: before each row that A's statement changes, also
          within stored functions. Needs --db postgres://user:pw@127.0.0.1:5432/name or mysql://

--b CMD          the other worker (default: the same as A). --c CMD adds a third, run after B.
--also HOST:PORT a second server, for example the cache beside the database. Commands reach it through
                 $PORT2 ($PORT3 for a third, and so on). The gaps are then the trips to all of
                 them, in order. This is where a cache and its database drift apart.
--service CMD    test a running server, in any language. It gets $PORT for its database and must
                 listen on $APP_PORT. A, B and observe then call it, for example with curl. The
                 gaps are the server's own trips, so this also shows races in the server's memory.
--plan FILE      a JSON file with the same options and "actions": {"name": "command", ...}.
                 Every pair of actions is tested, each action with itself too.

Default rule. pause and cross: good when the outcome equals some one-at-a-time order. kill and
lost: good when it equals one clean run. cut: good when A says ok and the state is that of a clean
run, or when A says it failed and nothing changed or all of it did. The outcome is what `observe` prints, plus, for pause and
cross, whether each worker succeeded and what it printed (--ignore-output leaves that out).

  --mode pause,kill,lost   choose the tests (this is the default; cross is slower, so ask for it)
  --only pause:7           replay one gap (cross:7,3 for a pair)
  --good REGEX             your own rule for the outcome
  --hide REGEX             text to ignore, such as times and random IDs
  --block 2                seconds before a worker counts as waiting for the other
  --show page.html         a page that plays each failure step by step, with the real messages
  --write-test test.sh     a script that repeats these failures: it fails now and passes once fixed
  --tls                    let a Postgres client use encryption (the replay is then unreadable)
  --json                   machine-readable result

Before testing, it checks that each worker succeeds alone and that the same run gives the same
outcome twice. Each lead is tried again and marked steady or not.

Exit code 0: no leads. 1: leads. 2: nothing could be tested.

Use a local, throwaway server only: setup runs before every single try, so an address that is not
on this machine is refused. Needs Linux, macOS or WSL.
A lead still needs the kill questions in find.md.
"""
import argparse, itertools, json, os, re, shlex, signal, socket, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import replay

class Refused(Exception): pass

class Wire:
    tls = False       # Postgres clients that ask for encryption are told there is none, so replays can be read
    """A relay that counts trips and calls at(k, stage) before delivery and before the reply."""
    def __init__(self, target, at, armed=True, tell=None, met=None):
        self.target, self.at, self.armed, self.trips = target, at, armed, 0
        self.lock, self.socks, self.tell, self.met = threading.Lock(), [], tell or (lambda kind, data: None), met
        T = target if isinstance(target, list) else [target]; self.srvs = [socket.create_server(("127.0.0.1", 0)) for _ in T]; self.port = Port(self.srvs[0].getsockname()[1]); self.port.more = [x.getsockname()[1] for x in self.srvs[1:]]
        for srv, t in zip(self.srvs, T): threading.Thread(target=self._accept, args=(srv, t), daemon=True).start()
    def _accept(self, srv, target):
        while True:
            try: c, _ = srv.accept()
            except OSError: return
            try: s = socket.create_connection(target)
            except OSError: c.close(); continue
            for x in (c, s): x.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.socks += [c, s]; st = {"asking": False, "trip": -1, "hello": b"" if self.met else None}
            threading.Thread(target=self._up, args=(c, s, st), daemon=True).start()
            threading.Thread(target=self._down, args=(s, c, st), daemon=True).start()
    def _up(self, c, s, st):
        try:
            while True:
                data = c.recv(65536)
                if not data: break
                if not self.tls and len(data) == 8 and data[4:] in (b"\x04\xd2\x16\x2f", b"\x04\xd2\x16\x30"): c.sendall(b"N"); continue
                if not st["asking"]:
                    with self.lock:
                        k = self.trips if self.armed else -1; self.trips += self.armed
                    st["asking"], st["trip"] = True, k; self.held = data
                    if k >= 0 and not self.at(k, "before"): return
                if self.armed: self.tell("say", data)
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
                    if st["trip"] >= 0 and not self.at(st["trip"], "after"): return
                if st["hello"] is not None:                       # the server names its session while a client signs in; works through Docker too
                    st["hello"] += data; n = session(st["hello"])
                    if n: self.met(n)
                    if n or len(st["hello"]) > 20000: st["hello"] = None
                if self.armed: self.tell("hear", data)
                c.sendall(data)
        except OSError: pass
        finally: self._shut(c)
    def _shut(self, x):
        try: x.shutdown(socket.SHUT_WR)
        except OSError: pass
    def close(self):
        for x in [*self.srvs, *self.socks]:
            try: x.close()
            except OSError: pass

def session(b):
    """The number of a database session, from the first bytes that the server sends. 0: not there yet."""
    if len(b) > 9 and b[3] == 0 and b[4] == 10 and (z := b.find(b"\0", 5)) > 0: return int.from_bytes(b[z+1:z+5], "little")       # MySQL greeting
    i = b[:1] == b"N"
    while i + 5 <= len(b):                                          # Postgres: letter, length, body
        n = int.from_bytes(b[i+1:i+5], "big")
        if b[i:i+1] == b"K" and i + 9 <= len(b): return int.from_bytes(b[i+5:i+9], "big")
        i += 1 + n
    return 0

def kill(p):
    try: os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError): pass

class Port(int):
    """The port of the first server, which also knows the ports of the others."""
    more = ()
def ports(p): return {"PORT": str(int(p)), **{f"PORT{i}": str(x) for i, x in enumerate(getattr(p, "more", ()), 2)}}

class Worker:
    """One command. .wait(t) is True once it has ended."""
    def __init__(self, cmd, env, limit):
        self.p = subprocess.Popen(cmd, shell=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                  errors="replace", env={**os.environ, **env}, start_new_session=True)
        self.limit, self.done, self.res, self.err = limit, threading.Event(), None, ""
        threading.Thread(target=self._read, daemon=True).start()
    def _read(self):
        try: out, self.err = self.p.communicate(timeout=self.limit)
        except subprocess.TimeoutExpired: kill(self.p); self.p.communicate(); self.res = ["STUCK", ""]
        else: self.res = ["ok" if self.p.returncode == 0 else f"exit {self.p.returncode}", out.strip()]
        self.done.set()
    def wait(self, t=None): return self.done.wait(t)
    def result(self): self.done.wait(); return self.res

class Runner:
    def __init__(self, o):
        self.o = o; self.target = [self.server(x) for x in [o.to, *(getattr(o, "also", None) or [])]]
        self.relay = Wire(self.target, lambda k, s: True); self.app = None
    def server(self, to):
        h, _, p = to.rpartition(":"); h = (h or "127.0.0.1").strip("[]")
        if not (p.isdigit() and all(a[4][0] in ("::1",) or a[4][0].startswith("127.") for a in self._where(h, p))):
            raise Refused(f"{to} is not a server on this machine. setup wipes data before every try, so use a local, throwaway one.")
        try: socket.create_connection((h, int(p)), 5).close()
        except OSError as e: raise Refused(f"Nothing is listening on {to}: {e}. Start the server first.")
        return h, int(p)
    def _where(self, h, p):
        try: return socket.getaddrinfo(h, int(p), type=socket.SOCK_STREAM)
        except OSError as e: raise Refused(f"Cannot find {h}: {e}")
    def start(self, cmd, port=None):
        env = ports(port or self.relay.port)
        if self.app: env["APP_PORT"] = str(self.app[1])
        return Worker(cmd, env, self.o.limit)
    def run(self, cmd, must=False):
        w = self.start(cmd); res = w.result()
        if must and res[0] != "ok": raise Refused(f"This command failed on its own, so nothing can be tested:\n  {cmd}\n{w.err or res}")
        return res
    # the server under test
    def serve(self, port):
        if not self.o.service: return
        with socket.create_server(("127.0.0.1", 0)) as s: app = s.getsockname()[1]
        self.app = None; w = Worker(self.o.service, {**ports(port), "APP_PORT": str(app)}, 3600); self.app = (w, app); end = time.time() + 30
        while time.time() < end and not w.wait(0):
            try: socket.create_connection(("127.0.0.1", app), .2).close(); return
            except OSError: time.sleep(.05)
        kill(w.p); raise Refused(f"The service did not start listening on $APP_PORT:\n  {self.o.service}\n{w.err}")
    def stop(self):
        if self.app: kill(self.app[0].p); self.app[0].wait(5); self.app = None
    def fresh(self): self.stop(); self.run(self.o.setup, True)
    def clean(self, x): return re.sub(self.o.hide, "~", x) if self.o.hide else x
    def outcome(self, **who):
        o = {"state": self.clean(self.run(self.o.observe, True)[1])}
        if not self.o.ignore_output: o.update({k: [v[0], self.clean(v[1])] for k, v in who.items()})
        return json.dumps(o, sort_keys=True, ensure_ascii=False)
    def finish_with(self, x):
        try: x.remove(); x.s.close()
        except (RuntimeError, OSError): pass
    def crew(self): return {"A": self.o.a, "B": self.o.b, **({"C": self.o.c} if self.o.c else {})}
    def normal(self, mode):
        good, crew = {}, self.crew(); both = mode in ("pause", "cross", "inside")
        for cmd in dict.fromkeys(crew.values() if both else [self.o.a]): self.fresh(); self.serve(self.relay.port); self.run(cmd, True)
        orders = list(itertools.permutations(crew)) if both else [("A",)]
        for order in orders + orders[:1]:
            self.fresh(); self.serve(self.relay.port); got = {n: self.run(crew[n]) for n in order}
            k = self.outcome(**(got if both else {})); name = " then ".join(order) if both else "one clean run"
            if order == orders[0] and good and k not in good:
                raise Refused(f"The same run gave two different outcomes, so nothing can be compared. Use --hide for times and IDs, or --ignore-output.\n  {list(good)[0]}\n  {k}")
            if name not in good.get(k, "").split(", "): good[k] = f"{good[k]}, {name}" if k in good else name
        if mode == "cut":
            clean = json.loads(next(iter(good)))["state"]; self.fresh(); self.serve(self.relay.port); start = json.loads(self.outcome())["state"]; self.stop()
            say = lambda a, st: json.dumps({"A": [a, ""], "state": st}, sort_keys=True, ensure_ascii=False)
            return {say("ok", clean): "it coped", say("failed", start): "it failed and nothing changed", say("failed", clean): "it failed after doing everything"}
        self.stop(); return good
    def inside(self, k, story, note, begin, box, extra):
        """Like pause, but the database holds A in the middle of a statement."""
        import inside; o, late = self.o, False
        try: db = inside.connect(o.db, dict(os.environ)); tables = db.install()
        except RuntimeError as e: raise Refused(str(e))
        if not tables: self.finish_with(db); raise Refused("No table could be watched. Check the database name in --db, and that the user owns the tables.")
        w = Wire(self.target, lambda k, s: True, armed=not o.service, tell=lambda kind, d: note("app" if o.service else "A", kind, replay.plain(d)), met=db.mark)
        try:
            db.stop_at(k); self.serve(w.port); w.armed = True; a = box["A"] = begin("A", o.a, None if o.service else w.port)
            while not (at := db.waiting()) and not a.wait(.01): pass
            if not at: return False, None, False
            note("tool", "pause", f"The database stops inside this call, before it changes {at[0].replace('/', ', ')}", at[1][:200])
            box["B"] = begin("B", o.b); late = not box["B"].wait(o.block)
            if o.c: box["C"] = begin("C", o.c); late |= not box["C"].wait(o.block)
            note("tool", "go", "The database goes on" + (", because the other has to wait for it" if late else "")); db.go(k)
            got = {n: box[n].result() for n in "ABC" if n in box}; [t.join(1) for n, t in list(box.items()) if n.startswith("tail")]
            self.finish_with(db); return True, self.outcome(**got), late
        except RuntimeError as e: raise Refused(str(e))
        finally: self.finish_with(db); w.close(); self.stop(); [x.close() for x in extra]
    def one(self, mode, k, story=None):
        """Returns (was the gap reached, outcome, did someone wait)."""
        o = self.o; self.fresh(); hit, ready, moved = threading.Event(), threading.Event(), threading.Event(); box = {"late": False}
        i, j = k if mode == "cross" else (k, None); log = threading.Lock(); extra = []
        def note(who, kind, text, more=""):
            if story is None: return
            with log:
                if kind in ("say", "hear") and story and story[-1]["who"] == who and story[-1]["kind"] == kind: story[-1]["text"] = (story[-1]["text"] + " · " + text)[:400]
                else: story.append(dict(who=who, kind=kind, text=text, more=more))
        def watch(n, w, cmd):
            def tail():
                w.done.wait()
                if w.res[0] == "exit -9": return
                note(n, "end", w.res[0] + (f": {self.clean(w.res[1])[:200]}" if w.res[1] else ""))
            if story is not None: box["tail" + n] = t = threading.Thread(target=tail, daemon=True); t.start()
            return w
        def begin(n, cmd, port=None):
            note(n, "start", cmd)
            if story is not None and port is None and not o.service:
                x = Wire(self.target, lambda k, s: True, tell=lambda kind, d: note(n, kind, replay.plain(d))); extra.append(x); port = x.port
            return watch(n, self.start(cmd, port), cmd)
        def at(n, stage):
            if n != i or stage != ("after" if mode == "lost" else "before") or hit.is_set(): return True
            if mode == "cut":
                hit.set(); note("tool", "kill", f"The connection breaks once. Never delivered: {replay.plain(w.held, 100)}")
                for x in list(w.socks):
                    try: x.shutdown(socket.SHUT_RDWR)
                    except OSError: pass
                return False
            hit.set(); ready.wait(o.limit); what = "The app" if o.service else "Worker A"
            if mode in ("kill", "lost"):
                note("tool", "kill", f"{what} is killed " + ("before this message is delivered" if mode == "kill" else "after the message arrived, before it hears the reply")); kill(self.app[0].p if self.app else box["A"].p); return False
            note("tool", "pause", f"{what} is paused here. Not sent yet: {replay.plain(w.held, 100)}")
            if mode == "cross":
                box["B"] = begin("B", o.b, box["wire"].port); end = time.time() + o.block
                while not (box["held"].is_set() or box["B"].wait(.01)) and time.time() < end: pass
            else:
                box["B"] = begin("B", o.b); box["late"] = not box["B"].wait(o.block)
                if o.c: box["C"] = begin("C", o.c); box["late"] |= not box["C"].wait(o.block)
            for n in "BC":
                if box.get("tail" + n) and box[n].wait(0): box["tail" + n].join(1)
            note("tool", "go", f"{what} goes on" + (", because the other has to wait for it" if mode == "pause" and box["late"] else "")); moved.set(); return True
        if mode == "inside": return self.inside(k, story, note, begin, box, extra)
        if mode == "cross":
            box["held"], go = threading.Event(), threading.Event()
            def at_b(n, stage):
                if n == j and stage == "before" and not box["held"].is_set(): note("tool", "pause", "Worker B is paused too"); box["held"].set(); go.wait(o.limit); note("tool", "go", "Worker B goes on")
                return True
            box["wire"] = Wire(self.target, at_b, tell=lambda kind, d: note("B", kind, replay.plain(d)))
        w = Wire(self.target, at, armed=not o.service, tell=lambda kind, d: note("app" if o.service else "A", kind, replay.plain(d))); self.serve(w.port); w.armed = True
        try:
            box["A"] = begin("A", o.a, None if o.service else w.port); ready.set(); a = box["A"]
            if mode == "cross":
                while not (moved.is_set() or a.wait(.01)): pass
                if hit.is_set(): moved.wait(o.limit); box["late"] = not a.wait(o.block)
                go.set()
            ra = a.result()
            if not hit.is_set() or (mode == "cross" and not box["held"].is_set()): return False, None, False
            if mode in ("pause", "cross"):
                moved.wait(o.limit); [t.join(o.limit) for n, t in list(box.items()) if n.startswith("tail")]; got = {"A": ra, "B": box["B"].result(), **({"C": box["C"].result()} if "C" in box else {})}
                return True, self.outcome(**got), box["late"]
            if mode == "cut": [t.join(1) for n, t in list(box.items()) if n.startswith("tail")]; return True, self.outcome(A=["ok" if ra[0] == "ok" else "failed", ""]), False
            if o.service: self.stop(); self.serve(self.relay.port)
            note("tool", "go", "Then it is run again, as a retry would"); begin("A", o.recover or o.a).result(); [t.join(1) for n, t in list(box.items()) if n.startswith("tail")]; return True, self.outcome(), False
        finally:
            w.close(); self.stop(); [x.close() for x in extra]
            if "wire" in box: box["wire"].close()
    def test(self, mode, only=None):
        good, o = self.normal(mode), self.o; r = dict(mode=mode, normal=good, leads=[], tried=0, waited=0, cut=False)
        bad = lambda out: not (re.search(o.good, out) if o.good else out in good)
        def attempt(k):
            hit, out, late = self.one(mode, k)
            if not hit: return False
            r["tried"] += 1; r["waited"] += late
            if bad(out):
                story = []; again = self.one(mode, k, story); steady = bool(again[0]) and again[1] == out
                r["leads"].append(dict(at=k, outcome=out, steady=steady, **({"story": story} if steady and not any(x["outcome"] == out and "story" in x for x in r["leads"]) else {})))
            return True
        if only is not None: attempt(only)
        elif mode == "cross":
            i = 0
            while r["tried"] < o.max:
                j = 0
                while r["tried"] < o.max and attempt((i, j)): j += 1
                if not j: break
                i += 1
        else:
            k = 0
            while k < o.max and attempt(k): k += 1
        r["cut"] = only is None and r["tried"] >= o.max; return r

SAYS = {"pause": "others let in", "cross": "both stopped halfway", "kill": "killed before delivery, then run again", "lost": "killed before the reply, then run again", "cut": "connection broken once", "inside": "database stopped inside a call"}
TITLE = {"pause": "Another worker gets in while the first is paused", "cross": "Two workers stop halfway, then both go on", "kill": "Killed before the message arrives, then run again", "lost": "The work was done, the reply was lost, so it ran again", "cut": "The connection broke once, halfway", "inside": "Another worker gets in while the database is inside one call"}
def text(r):
    L = [f"{r['mode']} ({SAYS[r['mode']]}): {r['tried']} gaps tried, {len(r['leads'])} gave a bad outcome" + (f", someone had to wait {r['waited']} times" if r["waited"] else "") + (" (stopped at --max)" if r["cut"] else "")]
    L += [f"  normal  {n}: {k}" for k, n in r["normal"].items()]; by = {}
    show = lambda k: ",".join(map(str, k)) if isinstance(k, (list, tuple)) else str(k)
    for x in r["leads"]: by.setdefault((x["outcome"], x["steady"]), []).append(x["at"])
    for (out, steady), ks in by.items(): L += [f"  LEAD    {out}", f"          at trip {' | '.join(map(show, ks[:12]))}{' ...' if len(ks) > 12 else ''}, {'steady' if steady else 'NOT steady: a second try differed'}. Replay: --only {r['mode']}:{show(ks[0])}"]
    for x in r["leads"]:
        if "story" in x: L += ["", f"          What happened at {r['mode']}:{show(x['at'])}", *replay.lines(x["story"])]
    if not r["tried"]: L.append("  NOTHING WAS TESTED: no trip went to the server through $PORT.")
    return "\n".join(L)

def write_test(o, jobs, res):
    """One line per different failure. Replays go by number, so rerun the whole test after a big change."""
    cmds = {t: e for t, e, _ in jobs}; L = ["#!/usr/bin/env bash", "# Repeats failures found by wire_test.py. Fails while the bug is there, passes once it is fixed.", "# Exit 0: fixed. 1: the bug is there. 2: could not test. Needs the same throwaway server on " + o.to,
        f'tool="${{WIRE_TEST:-{os.path.abspath(__file__)}}}"', '[ -f "$tool" ] || { echo "Set WIRE_TEST to the path of wire_test.py" >&2; exit 2; }', "failed=0"]
    for r in res:
        if not r["leads"]: continue
        full = {**{n: getattr(o, n) for n in ("to", "setup", "observe", "c", "service", "recover", "good", "hide", "db")}, **cmds[r["pair"]]}
        args = " ".join(f"--{n} {shlex.quote(v)}" for n, v in full.items() if v) + "".join(f" --also {shlex.quote(x)}" for x in o.also or []) + f" --block {o.block:g} --limit {o.limit:g}" + (" --ignore-output" if o.ignore_output else "") + (" --tls" if o.tls else "")
        L.append(f'python3 "$tool" --mode {r["mode"]} {args}; code=$?; [ $code = 2 ] && exit 2; [ $code = 0 ] || failed=1')
    with open(o.write_test, "w") as f: f.write("\n".join(L + ["exit $failed", ""]))
    os.chmod(o.write_test, 0o755)

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a = p.add_argument
    for n in ("plan", "to", "setup", "a", "b", "c", "observe", "service", "recover", "only", "good", "hide", "db", "show", "write-test"): a("--" + n)
    a("--also", action="append")
    a("--mode", default="pause,kill,lost"); a("--json", action="store_true"); a("--ignore-output", action="store_true"); a("--tls", action="store_true")
    a("--block", type=float, default=2); a("--limit", type=float, default=60); a("--max", type=int, default=200)
    o = p.parse_args(); jobs = []; Wire.tls = o.tls
    try:
        if o.plan:
            plan = json.load(open(o.plan)); acts = plan.pop("actions"); p.set_defaults(**{k.replace("-", "_"): v for k, v in plan.items()}); o = p.parse_args()
            for x, y in itertools.product(acts, repeat=2): jobs.append((f"{x} + {y}", dict(a=acts[x], b=acts[y]), [m for m in o.mode.split(",") if m in ("pause", "cross", "inside") or x == y]))
        else: jobs.append(("", dict(a=o.a, b=o.b or o.a), o.mode.split(",")))
        missing = [n for n in ("to", "setup", "observe") if not getattr(o, n)] + ([] if o.plan or o.a else ["a"])
        if missing: raise Refused("Missing: " + ", ".join("--" + m for m in missing))
        unknown = {m for _, _, ms in jobs for m in ms} - set(SAYS)
        if unknown: raise Refused(f"Unknown mode: {', '.join(unknown)}")
        if any("inside" in ms for _, _, ms in jobs) and not o.db: raise Refused("--mode inside needs --db postgres://... or mysql://...")
        if o.service and "cross" in o.mode: raise Refused("cross does not work with --service yet. Use pause.")
        res = []
        for title, extra, modes in jobs:
            only = None
            if o.only and ":" not in o.only: raise Refused("--only takes a mode and a number, such as pause:4. For a whole mode use --mode pause.")
            if o.only: m, _, k = o.only.partition(":"); modes = [m]; only = tuple(map(int, k.split(","))) if "," in k else int(k)
            R = Runner(argparse.Namespace(**{**vars(o), **extra}))
            for m in modes:
                r = dict(pair=title, **R.test(m, only)); res.append(r)
                if not o.json: print((f"\n## {title}\n" if title else "\n") + text(r) if title or len(res) > 1 else text(r), flush=True)
    except (Refused, OSError, json.JSONDecodeError, KeyError) as e: print(e if isinstance(e, Refused) else repr(e), file=sys.stderr); sys.exit(2)
    if o.show: replay.write([dict(title=(r["pair"] + ": " if r["pair"] else "") + TITLE[r["mode"]], outcome=x["outcome"], normal=list(r["normal"]), steps=x["story"]) for r in res for x in r["leads"] if "story" in x] or [dict(title="No failures found", outcome="", normal=[], steps=[])], o.show)
    if o.write_test: write_test(o, jobs, res)
    if o.json: print(json.dumps(res, indent=1, ensure_ascii=False))
    if o.plan and not o.json: hot = [r for r in res if r["leads"]]; print(f"\n{len(res)} tests, {len(hot)} with leads: " + ("; ".join(f"{r['pair']} ({r['mode']})" for r in hot) or "none"))
    sys.exit(2 if not all(r["tried"] for r in res) else 1 if any(r["leads"] for r in res) else 0)

if __name__ == "__main__": main()
