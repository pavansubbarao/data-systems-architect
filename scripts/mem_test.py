#!/usr/bin/env python3
"""Try every gap in a program's MEMORY, in JavaScript, TypeScript, Java, Go, Ruby, C, C++ or Rust.

    python mem_test.py scenario.mjs --trace src/

Write one small scenario that calls the project's real code. Worker A is stopped at every gap in
the traced code, worker B runs from start to end, then A goes on. Each try is a fresh process.

  Language       Scenario file must have                                        A gap is
  .mjs .js .ts   export setup(), a(w), b(w), observe(w), async or not           after each await
  .rb            module Scenario with self.setup, self.a(w), self.b(w), ...     each line
  .java          class Scenario with public static Object setup(),              each line
                 void a(Object w), void b(Object w), Object observe(Object w)
  .go            in the package under test: func GapSetup() any,                each statement of
                 GapA(w any), GapB(w any), GapObserve(w any) string             that package
  .c .cc .cpp    void *gap_setup(void); void gap_a(void *w); void gap_b(void    each read or write
                 *w); void gap_observe(void *w, char *out, size_t size);        of memory
  .rs            the same four as #[no_mangle] extern "C" functions             the same

b may be left out: then A runs against itself. For Python use gap_test.py.

  --trace TEXT   only stop in files whose path contains this (default: the scenario's folder)
  --cp PATH      Java class path. Kotlin and Scala classes work too
  --flags "..."  extra compiler flags or files, such as "-Isrc src/queue.c" or "--extern q=libq.rlib"
  --only 17      replay one gap     --ok REGEX   your own rule for the outcome     --json
  --block 1      seconds before B counts as waiting for A      --max 400   most gaps to try
  --show F.html  a page that plays each failure step by step

Default rule: good when the outcome equals A-then-B or B-then-A. Exit code 0: no leads. 1: leads.
2: nothing could be tested. It needs node 22.15+, a JDK 17+, go 1.21+, ruby 3, clang or rustc,
only for the language you test. PHP and Redis scripts share no memory between workers, so there
is nothing to test here: use wire_test.py.
"""
import argparse, json, os, re, shlex, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); MEM = os.path.join(HERE, "mem"); sys.path.insert(0, HERE)
import replay

class Refused(Exception): pass
def build(cmd, **kw):
    try: p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    except FileNotFoundError as e: raise Refused(f"This needs {e.filename}, which is not installed.")
    if p.returncode: raise Refused(f"Could not build the scenario:\n  {' '.join(cmd)[:300]}\n{(p.stderr or p.stdout)[-3000:]}")

def prepare(o, tmp):
    """Builds the scenario. Returns (command, extra environment, folder to run in)."""
    f = os.path.abspath(o.scenario); d, ext = os.path.dirname(f), os.path.splitext(f)[1]; flags = shlex.split(o.flags or "")
    if ext in (".mjs", ".js", ".ts", ".mts", ".cjs"): return ["node", "--no-warnings", "--expose-internals", *flags, os.path.join(MEM, "gap.mjs"), f], {}, d
    if ext == ".rb": return ["ruby", *flags, os.path.join(MEM, "gap.rb"), f], {}, d
    if ext == ".java":
        cp = os.pathsep.join(filter(None, [tmp, o.cp])); build(["javac", "-g", "-nowarn", "-d", tmp, "-cp", cp, "-sourcepath", d, *flags, f, os.path.join(MEM, "Gap.java")])
        return ["java", "-cp", cp, "GapDriver", cp], {}, d
    if ext == ".go":
        tool = os.path.join(tmp, "instrument"); over = os.path.join(tmp, "overlay.json"); exe = os.path.join(tmp, "gap.test")
        build(["go", "build", "-o", tool, os.path.join(MEM, "instrument.go")], cwd=tmp, env={**os.environ, "GO111MODULE": "off", "GOFLAGS": ""}); build([tool, d, f, tmp, over, o.trace or ""])
        build(["go", "test", "-c", "-vet=off", "-overlay", over, "-o", exe, *flags, "."], cwd=d); return [exe, "-test.run", "^TestGapScenario$"], {}, d
    if ext in (".c", ".cc", ".cpp", ".cxx", ".rs"):
        exe, cov = os.path.join(tmp, "gap"), ["-fsanitize-coverage=func,trace-loads,trace-stores"]; main = os.path.join(tmp, "main.o")
        build(["clang", "-g", "-O0", "-c", os.path.join(MEM, "gap_main.c"), "-o", main])
        if ext == ".rs":
            lib = os.path.join(tmp, "libscenario.a"); args = ["-sanitizer-coverage-level=1", "-sanitizer-coverage-trace-loads", "-sanitizer-coverage-trace-stores"]
            build(["rustc", "-g", "--edition", "2021", "--crate-type", "staticlib", "-Cpasses=sancov-module", *(f"-Cllvm-args={a}" for a in args), "-o", lib, *flags, f]); build(["clang", main, lib, "-lpthread", "-ldl", "-lm", "-no-pie", "-rdynamic", "-o", exe])
        else:
            cc = "clang" if ext == ".c" else "clang++"; obj = [x for x in flags if x.endswith((".c", ".cc", ".cpp", ".cxx"))]; rest = [x for x in flags if x not in obj]; made = []
            for i, x in enumerate([f, *obj]): made.append(os.path.join(tmp, f"part{i}.o")); build([cc, "-g", "-O0", *cov, *(y for y in rest if not y.endswith((".o", ".a", ".so")) and not y.startswith("-l")), "-c", x, "-o", made[-1]])
            build([cc, *made, main, *(y for y in rest if y.endswith((".o", ".a", ".so")) or y.startswith(("-l", "-L"))), "-lpthread", "-no-pie", "-rdynamic", "-o", exe])
        return [exe], {}, d
    raise Refused(f"No runner for {ext or 'this file'}. For Python use gap_test.py.")

class Tester:
    def __init__(self, o, tmp):
        self.o = o; self.cmd, self.env, self.dir = prepare(o, tmp); self.trace = o.trace or (os.path.basename(self.dir) + os.sep if o.scenario.endswith((".mjs", ".js", ".ts", ".rb", ".mts", ".cjs")) else "")
    def run(self, mode, k=-1):
        env = {**os.environ, **self.env, "GAP_MODE": mode, "GAP_AT": str(k), "GAP_TRACE": self.trace, "GAP_BLOCK": str(self.o.block)}
        try: p = subprocess.run(self.cmd, capture_output=True, text=True, errors="replace", env=env, cwd=self.dir, timeout=self.o.limit)
        except subprocess.TimeoutExpired: return dict(hit=True, late=True, outcome="STUCK: a side never finished", where="", steps=[])
        except FileNotFoundError as e: raise Refused(f"This needs {e.filename}, which is not installed.")
        m = re.findall(r"^GAP (\{.*\})$", p.stdout, re.M)
        if m: r = json.loads(m[-1]); r["where"] = self.place(r.get("where", "")); r["steps"] = r.get("steps") or []; return r
        if mode == "pause": return dict(hit=True, late=False, outcome=f"CRASHED: exit {p.returncode} {(p.stderr.strip().splitlines() or [''])[-1][:200]}", where="", steps=[])
        raise Refused(f"The scenario did not finish when run normally ({mode}):\n{(p.stderr or p.stdout)[-2500:]}")
    def place(self, w):
        """Turns a stack of addresses into the line of the project's own code that was running."""
        if not w.startswith("0x"): return w
        stack = [hex(int(x, 16) - (i > 0)) for i, x in enumerate(w.split())]
        try: got = subprocess.run(["llvm-symbolizer", "--functions=short", "--output-style=JSON", "-e", self.cmd[0], *stack], capture_output=True, text=True).stdout
        except FileNotFoundError: got = ""
        for f in (y for x in got.splitlines() if x.startswith(("{", "[")) for z in ([json.loads(x)] if x[0] == "{" else json.loads(x)) for y in z.get("Symbol", [])):
            name = f["FileName"]
            if (self.trace in name if self.trace else name.startswith(self.dir)) and os.path.isfile(name) and f["Line"]:
                line = open(name, errors="replace").read().splitlines()[f["Line"] - 1].strip()[:120]; return f"{os.path.basename(name)}:{f['Line']}  {line}"
        return stack[0]
    def test(self):
        good = {}
        for m in ("A then B", "B then A", "A then B"):
            out = self.run(m)["outcome"]
            if m[0] == "A" and good and out not in good: raise Refused(f"The same run gave two different outcomes, so nothing can be compared. Leave out times and random IDs in observe.\n  {list(good)[0]}\n  {out}")
            if m not in good.get(out, "").split(", "): good[out] = f"{good[out]}, {m}" if out in good else m
        r = dict(mode="memory", normal=good, leads=[], tried=0, waited=0, cut=False); o = self.o; k = o.only or 0
        while k < (o.max if o.only is None else o.only + 1):
            x = self.run("pause", k)
            if not x["hit"]: break
            r["tried"] += 1; r["waited"] += bool(x["late"])
            if not (re.search(o.ok, x["outcome"]) if o.ok else x["outcome"] in good):
                y = self.run("pause", k); r["leads"].append(dict(at=k, where=x["where"], outcome=x["outcome"], steady=y["outcome"] == x["outcome"], story=x["steps"]))
            k += 1
        r["cut"] = o.only is None and k >= o.max; return r

def text(r):
    L = [f"memory (B let in while A is stopped): {r['tried']} gaps tried, {len(r['leads'])} gave a bad outcome" + (f", B had to wait {r['waited']} times" if r["waited"] else "") + (" (stopped at --max)" if r["cut"] else "")]
    L += [f"  normal  {n}: {k}" for k, n in r["normal"].items()]; by = {}
    for x in r["leads"]: by.setdefault((x["outcome"], x["steady"]), {}).setdefault(x["where"], x["at"])
    for (out, steady), spots in by.items():
        items = list(spots.items()); L += [f"  LEAD    {out}", f"          at {len(items)} place(s), {'steady' if steady else 'NOT steady: a second try differed'}. Replay one with --only <number>:"]
        L += [f"            {k:>4}  {w}" for w, k in items[:5]] + (["             ..."] if len(items) > 5 else [])
    if not r["tried"]: L.append("  NOTHING WAS TESTED: worker A never reached a gap in the traced code. Check --trace.")
    return "\n".join(L)

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a = p.add_argument
    a("scenario"); [a("--" + n) for n in ("trace", "cp", "flags", "ok", "show")]; a("--only", type=int); a("--json", action="store_true"); a("--block", type=float, default=1); a("--limit", type=float, default=60); a("--max", type=int, default=400)
    o = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            if not os.path.isfile(o.scenario): raise Refused(f"No such file: {o.scenario}")
            r = Tester(o, tmp).test()
        except Refused as e: print(e, file=sys.stderr); sys.exit(2)
    if o.show:
        seen, S = set(), []
        for x in r["leads"]:
            if x["outcome"] not in seen: seen.add(x["outcome"]); S.append(dict(title=f"Worker A stopped at {x['where'] or 'a gap'}", outcome=x["outcome"], normal=list(r["normal"]), steps=x["story"] or [dict(who="tool", kind="pause", text=f"Worker A is stopped at {x['where']}"), dict(who="B", kind="end", text="runs from start to end"), dict(who="tool", kind="go", text="Worker A goes on"), dict(who="A", kind="end", text="finishes")]))
        replay.write(S or [dict(title="No failures found", outcome="", normal=[], steps=[])], o.show)
    print(json.dumps(r, indent=1, ensure_ascii=False) if o.json else text(r)); sys.exit(2 if not r["tried"] else 1 if r["leads"] else 0)

if __name__ == "__main__": main()
