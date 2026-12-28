#!/usr/bin/env python3
"""Find the actions you forgot. Lists every write to shared data and says which no planned action makes.

    python discover.py --plan actions.json --to 127.0.0.1:5432 --run "npm test" --src src/

--run CMD   run anything real (your tests, a script, the app under light use) with $PORT pointing
            here, and read the writes it sends. Repeat --run for more commands
--src DIR   read source files in any language for SQL writes and Redis write calls, so code that
            the run never reaches is seen too. Repeat --src for more folders
--plan F    the plan for wire_test.py. Each action is run and recorded, then compared
--json      machine-readable result

It understands the plain protocols of Postgres, MySQL and MariaDB, Redis, and HTTP. A write is
named by what it does and where: "update jobs", "redis set lock:*", "POST /orders/*". Two different
statements that write the same table are kept apart, so "pay" does not hide "refund". Where an ORM
builds the SQL, only --run can see it. Encrypted connections cannot be read; a Postgres client
that merely prefers encryption is told that there is none.

Exit code 0: every write found is covered. 1: some are not. 2: nothing could be read.
Local, throwaway servers only, as with wire_test.py: a plan's setup wipes data.
"""
import argparse, collections, json, os, re, struct, sys, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wire_test as W

NAME = r'((?:(?:\$\{[^}]*\}|#\{[^}]*\}|\{\w+\}|["`\[]?[A-Za-z_][\w$]*["`\]]?)\.)?["`\[]?[A-Za-z_][\w$]*["`\]]?)'
SQL = [("insert", rf"\b(?:insert|replace)\s+(?:ignore\s+)?into\s+{NAME}"), ("update", rf"\bupdate\s+(?:only\s+)?{NAME}(?:\s+(?:as\s+)?\w+)?\s+set\b"),
       ("delete", rf"\bdelete\s+from\s+(?:only\s+)?{NAME}"), ("merge", rf"\bmerge\s+into\s+{NAME}"), ("truncate", rf"\btruncate\s+(?:table\s+)?{NAME}"),
       ("insert", rf"\bcopy\s+{NAME}\s*(?:\([^)]*\))?\s+from\b"), ("call", rf"\bcall\s+{NAME}\s*\(")]
SQL = [(v, re.compile(p, re.I)) for v, p in SQL]
REDIS = set("""set setnx setex psetex getset getdel append incr incrby incrbyfloat decr decrby mset msetnx del unlink expire pexpire persist rename hset hsetnx hmset hincrby
hincrbyfloat hdel lpush rpush lpushx rpushx lpop rpop lrem lset ltrim linsert lmove rpoplpush brpoplpush blmove blpop brpop sadd srem spop smove zadd zrem zincrby zpopmin zpopmax
zremrangebyscore zremrangebyrank xadd xdel xack xclaim xautoclaim xtrim setbit pfadd publish eval evalsha fcall flushdb flushall copy restore""".split())
CODE = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".kt", ".scala", ".rb", ".php", ".cs", ".c", ".cc", ".cpp", ".h", ".ex", ".exs", ".clj", ".sql", ".lua", ".sh", ".pl", ".swift", ".dart", ".xml"}
SKIP = re.compile(r"(^|/)(\.git|node_modules|vendor|dist|build|target|\.venv|venv|__pycache__|site-packages|tests?|__tests__|spec|migrations?|fixtures)(/|$)|(_test\.|\.test\.|\.spec\.|test_)", re.I)

def bare(n): return re.sub(r'["`\[\]]', "", n).split(".")[-1].lower()
def shape(key): return re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}|[0-9a-f]{12,}|\d+|\{[^}]*\}|\$\{[^}]*\}|%[sd]", "*", key)
def finger(q):
    """One statement with its values blanked out, except short words such as a state."""
    q = re.sub(r"\s+", " ", re.sub(r"\$\d+|\?|:\w+\b|%s|\b\d+(?:\.\d+)?\b", "?", q)).strip().rstrip(";").lower()
    q = re.sub(r"'((?:[^']|'')*)'", lambda m: m[0] if re.fullmatch(r"\w{1,20}", m[1]) else "?", q); return re.sub(r"\s*([=<>,()])\s*", r"\1", re.sub(r'["`]', "", q))[:300]
def sql_writes(q):
    whole = q; q = re.sub(r"--[^\n]*|/\*.*?\*/", " ", q, flags=re.S); q = re.sub(r"'(?:[^']|'')*'", "''", q)
    out = {f"{v} {bare(m[1])}" for v, p in SQL for m in p.finditer(q)}
    return {(w, finger(whole)) for w in out if w.split()[1] not in ("set", "skip", "of", "nowait", "select")}

class Tap(W.Wire):
    """The relay, but it keeps what clients send, one buffer per connection."""
    def __init__(self, target): self.sent = collections.defaultdict(bytearray); super().__init__(target, lambda k, s: True)
    def _up(self, c, s, st):
        buf = self.sent[id(c)]
        try:
            while True:
                data = c.recv(65536)
                if not data: break
                if not buf and data[4:8] in (b"\x04\xd2\x16\x2f", b"\x04\xd2\x16\x30") and len(data) == 8: c.sendall(b"N"); continue      # no encryption here
                buf += data; s.sendall(data)
        except OSError: pass
        finally: self._shut(s)
    def writes(self): return set().union(*(parse(bytes(b)) for b in self.sent.values())) if self.sent else set()

def parse(b):
    out = set()
    if re.match(rb"(GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS) \S+ HTTP/", b):
        return {(f"{m[1].decode()} {shape(m[2].decode(errors='replace').split('?')[0])}", "") for m in re.finditer(rb"(POST|PUT|PATCH|DELETE) (\S+) HTTP/1", b)}
    if b[4:8] == b"\0\3\0\0":                                                      # Postgres 3.0
        i = struct.unpack(">I", b[:4])[0]
        while i + 5 <= len(b):
            t, n = b[i:i+1], struct.unpack(">I", b[i+1:i+5])[0]; body = b[i+5:i+1+n]
            if t == b"Q": out |= sql_writes(body.decode(errors="replace"))
            elif t == b"P": out |= sql_writes(body.split(b"\0", 2)[1].decode(errors="replace"))
            i += 1 + max(n, 4)
        return out
    if b[:1] == b"*" or re.match(rb"[A-Za-z]{2,12}( |\r\n)", b):                    # Redis
        i, cmds = 0, []
        while i < len(b):
            if b[i:i+1] == b"*":
                try:
                    e = b.index(b"\r\n", i); n = int(b[i+1:e]); i, a = e + 2, []
                    for _ in range(n): e = b.index(b"\r\n", i); z = int(b[i+1:e]); a.append(b[e+2:e+2+z]); i = e + 4 + z
                    cmds.append(a)
                except ValueError: break
            else: e = b.find(b"\n", i); e = len(b) if e < 0 else e; cmds.append(b[i:e].split()); i = e + 1
        for a in cmds:
            if a and a[0].decode(errors="replace").lower() in REDIS:
                v = a[0].decode().lower(); k = a[3] if v in ("eval", "evalsha", "fcall") and len(a) > 3 else a[1] if len(a) > 1 else b""
                out.add((f"redis {v} {shape(k.decode(errors='replace'))}".strip(), ""))
        return out
    i = 0                                                                          # MySQL: length, number, command
    while i + 5 <= len(b):
        n = int.from_bytes(b[i:i+3], "little")
        if b[i+3] == 0 and b[i+4] in (3, 22): out |= sql_writes(b[i+5:i+4+n].decode(errors="replace"))
        i += 4 + n
    return out

def statement(text, at):
    """The SQL string around a match in source code: from its opening quote to the closing one."""
    q = max(text.rfind(c, max(0, at - 1500), at) for c in "\"'`"); end = len(text) if q < 0 else text.find(text[q], at)
    return text[(q + 1 if q >= 0 else at):(end if end > 0 else at + 600)][:2000] if q >= 0 else text[at:].split(";")[0][:2000]

def scan(folder):
    found = collections.defaultdict(list); loud = re.compile(r"\b(TRUNCATE|CALL|MERGE)\b")
    call = re.compile(r"\b\w*(?:redis|rdb|client|conn|connection|cache|pipe|pipeline|multi|tx)\w*(?:\(\))?\s*(?:\.|->|::)\s*(\w+)\s*\(\s*(?:ctx\s*,\s*)?([^,)\n]*)", re.I)
    for d, ds, fs in os.walk(folder):
        ds[:] = [x for x in ds if not SKIP.search("/" + x + "/") and not x.startswith(".")]
        for f in fs:
            p = os.path.join(d, f); rel = os.path.relpath(p, folder); ext = os.path.splitext(f)[1].lower()
            if ext not in CODE or SKIP.search(rel): continue
            text = open(p, encoding="utf-8", errors="replace").read()
            if max(map(len, text.split("\n"))) > 3000: continue                    # minified
            place = lambda at: f"{rel}:{text.count(chr(10), 0, at) + 1}"
            for v, pat in SQL:
                for m in pat.finditer(text):
                    if bare(m[1]) in ("set", "skip", "of", "nowait", "select", "the", "a", "this", "it", "an", "all", "from", "if", "with"): continue
                    if v in ("truncate", "call", "merge") and ext != ".sql" and not loud.match(m[0]): continue
                    found[(f"{v} {bare(m[1])}", finger(statement(text, m.start())))].append(place(m.start()))
            for m in call.finditer(text):
                lit = re.match(r"[fbrFBR]?([\"'`])(.*)\1$", m[2].strip()); v = m[1].lower()
                if v in REDIS and v not in ("set", "delete", "copy", "publish", "append") or (v in REDIS and lit): found[(f"redis {v} {shape(lit[2]) if lit else '*'}", "")].append(place(m.start()))
    return found

def same(a, b):
    """'redis set lock:*' covers 'redis set lock:main'."""
    (a, x), (b, y) = a, b
    if x and y: return a == b and alike(x, y)
    return a == b or re.fullmatch(re.escape(a).replace(r"\*", ".*"), b) or re.fullmatch(re.escape(b).replace(r"\*", ".*"), a)
def alike(x, y):
    """Same statement, or one is the other with a value filled in or a clause added."""
    words = lambda q: set(re.findall(r"[a-z_]\w*|'\w+'", q)); a, b = words(x), words(y); fixed = lambda t: {w for w in t if w[0] == "'"}
    if fixed(a) and fixed(b) and fixed(a) != fixed(b): return False            # state = 'paid' is not state = 'refunded'
    return x == y or len(a & b) >= .8 * max(len(a), len(b))
def thing(w): p = w[0].split(None, 2); return p[-1] if p[0] == "redis" else p[1]

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--to"); p.add_argument("--plan"); p.add_argument("--run", action="append", default=[]); p.add_argument("--src", action="append", default=[]); p.add_argument("--json", action="store_true"); p.add_argument("--limit", type=float, default=900)
    o = p.parse_args(); plan = json.load(open(o.plan)) if o.plan else {}; to = o.to or plan.get("to"); acts, seen = {}, collections.defaultdict(list)
    try:
        if not (o.run or o.src): raise W.Refused("Give --run, --src or both, so there is something to compare with the plan.")
        if o.run or plan:
            if not to: raise W.Refused("Missing: --to")
            R = W.Runner(argparse.Namespace(to=to, setup=plan.get("setup"), limit=o.limit, service=plan.get("service")))
        for name, cmd in plan.get("actions", {}).items():
            R.fresh(); tap = Tap(R.target); R.serve(tap.port)
            w = R.start(cmd, None if plan.get("service") else tap.port); w.result(); R.stop(); acts[name] = tap.writes(); tap.close()
        for cmd in o.run:
            tap = Tap(R.target); w = R.start(cmd, tap.port); res = w.result()
            if res[0] != "ok": print(f"Note: this command ended with '{res[0]}', so the list may be short: {cmd}", file=sys.stderr)
            for x in tap.writes(): seen[x].append("run")
            tap.close()
        for d in o.src:
            for x, where in scan(d).items(): seen[x] += where
    except (W.Refused, OSError) as e: print(e, file=sys.stderr); sys.exit(2)
    covered = set().union(*acts.values()) if acts else set(); missing = {x: sorted(set(v)) for x, v in seen.items() if not any(same(x, c) for c in covered)}
    by = collections.defaultdict(set)
    for n, ws in acts.items():
        for x in ws: by[thing(x)].add(n)
    if o.json: print(json.dumps(dict(actions={k: sorted(x for x, _ in v) for k, v in acts.items()}, missing=[dict(write=x, statement=q, where=v, shares_with=sorted(by.get(thing((x, q)), []))) for (x, q), v in missing.items()], shared={k: sorted(v) for k, v in by.items()}), indent=1))
    else:
        if acts: print("Your actions write:"); [print(f"  {n:16} {', '.join(sorted({x for x, _ in v})) or 'nothing'}") for n, v in acts.items()]; print()
        print(f"{len(seen)} different writes found" + (f", {len(missing)} not covered by any action" if acts else ". Each one belongs to some action: put those in a plan") + (":" if missing else "."))
        for x, v in sorted(missing.items(), key=lambda t: (not by.get(thing(t[0])), t[0])):
            who = by.get(thing(x)); print(f"  {'MISSING' if acts else 'WRITE'}  {x[0]:30} {', '.join(v[:3])}{' ...' if len(v) > 3 else ''}" + (f"   <- touches what {', '.join(sorted(who))} writes: add this one first" if who else "") + (f"\n           {x[1][:150]}" if x[1] else ""))
    sys.exit(2 if not seen else 1 if missing else 0)

if __name__ == "__main__": main()
