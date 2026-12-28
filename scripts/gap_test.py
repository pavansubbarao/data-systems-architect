#!/usr/bin/env python3
"""Try every gap: pause real code at each step, let a second worker in, kill it or cancel it there.

    from gap_test import interleave, crash_retry, interleave_async, cancel_async, report, check

    report(interleave(setup, a, b, observe, trace=["myproject/"]))        # threads
    report(crash_retry(setup, a, a, observe, trace=["myproject/"]))       # process killed, then retried
    report(interleave_async(setup, a, b, observe, trace=["myproject/"]))  # asyncio tasks
    report(cancel_async(setup, a, recover, observe, trace=["myproject/"], ok=...))  # shutdown or timeout

setup()              builds a fresh, isolated world and returns it (ctx)
a(ctx), b(ctx)       the two real actions
observe(ctx, ra, rb) returns what a user would care about, as a plain comparable value
                     (ra and rb are None in crash_retry and cancel_async)
trace                parts of file paths; only lines in these files are used as gaps
ok(outcome)          optional: your own rule for a good outcome, in place of the default below
only=17              optional: replay just gap 17, for a debugger or a regression test
c=action             optional, interleave only: a third worker, run in the gap after b
fine=True            optional, interleave and crash_retry: also stop inside a line, at every
                     bytecode step. Slower. It finds `n += 1`, which is not one step

Default rule. interleave: an outcome is good when it equals A-then-B or B-then-A.
crash_retry and cancel_async: when it equals one clean run. The last gap in crash_retry is
"A finished but nobody heard". If work may be picked up later (a lease, a retry), make
`recover` go on until everything has settled, or you get false leads.

To see a failure: show(result, "page.html", setup, a, b, trace) writes a page that plays it.

In a test suite: check(interleave(...)) raises AssertionError with the report, and also when
nothing was tested. Results are plain dicts, so json.dumps works for CI.

Run it only on a local, throwaway copy and database. crash_retry needs Linux, macOS or WSL.
It covers one pause per run. An outcome that changes between two identical runs is refused.
A lead still needs the kill questions in find.md. No lead does not mean no bug.
"""
import asyncio, inspect, itertools, linecache, os, sys, threading, types

def _call(fn, ctx):
    try: return ("ok", fn(ctx))
    except Exception as e: return ("raised", type(e).__name__)

def _tracer(trace, on_line, fine=False):
    def local(frame, event, arg):
        if event == ("opcode" if fine else "line"): on_line(frame)
        return local
    def glob(frame, event, arg):
        if not any(t in frame.f_code.co_filename for t in trace): return None
        if fine: frame.f_trace_opcodes = True
        return local
    return glob

def _warm_up(setup, a, trace, teardown):
    """Python 3.13 skips bytecode events the first time code is traced after a line trace."""
    def run(): sys.settrace(_tracer(trace, lambda f: None, True)); _call(a, ctx); sys.settrace(None)
    ctx = setup(); t = threading.Thread(target=run); t.start(); t.join(); _teardown(teardown, ctx)

def _steady(first, second):
    if first != second: raise ValueError(f"The same run gave two different outcomes, so nothing can be compared. Leave out times and random IDs in observe.\n  {first}\n  {second}")

def _where(frame):
    f, n = frame.f_code.co_filename, frame.f_lineno
    return f"{f}:{n} ({frame.f_code.co_name})  {linecache.getline(f, n).strip()[:80]}"

def _values(frame):
    out = [f"{k} = {v!r}" for k, v in frame.f_locals.items() if isinstance(v, (int, float, str, bool, type(None))) and len(repr(v)) < 40]
    return ", ".join(out[:5])

def _teller(steps, who):
    def on_line(frame):
        f = frame.f_code; code = linecache.getline(f.co_filename, frame.f_lineno).strip()[:120]
        steps.append(dict(who=who, kind="run", text=code, more=f"{os.path.basename(f.co_filename)}:{frame.f_lineno} {f.co_name}" + (f"; {_values(frame)}" if _values(frame) else "")))
    return on_line

def story(setup, a, b, trace, gap, teardown=None, block=1.0, c=None, keep=8):
    """Replay gap number `gap` of interleave(a, b) and return its steps, for show()."""
    ctx, steps, hit, go, n = setup(), [], threading.Event(), threading.Event(), [0]
    def traced(fn, who, hook):
        def run(): sys.settrace(_tracer(trace, hook)); r = _call(fn, ctx); sys.settrace(None); steps.append(dict(who=who, kind="end", text=f"{r[0]}: {r[1]!r}"[:200])); hit.set()
        t = threading.Thread(target=run, daemon=True); t.start(); return t
    tell = _teller(steps, "A")
    def hook(frame):
        if n[0] == gap: steps.append(dict(who="tool", kind="pause", text="Worker A is paused before its next line")); hit.set(); go.wait()
        n[0] += 1; tell(frame)
    ta = traced(a, "A", hook); hit.wait(); late = False
    for fn, who in ((b, "B"), (c, "C")):
        if fn: t = traced(fn, who, _teller(steps, who)); t.join(block); late |= t.is_alive(); last = t
    steps.append(dict(who="tool", kind="go", text="Worker A goes on" + (", because the other has to wait for it" if late else ""))); go.set(); ta.join(30); last.join(30); _teardown(teardown, ctx)
    out, runs = [], [list(x) for _, x in itertools.groupby(steps, key=lambda s: s["who"])]      # long stretches: show both ends
    for x in runs: out += x if len(x) <= keep else x[:2] + [dict(who="tool", kind="note", text=f"{len(x) - keep} more lines")] + x[2 - keep:]
    return out

def show(result, page, setup, a, b, trace, **more):
    """Write a page that plays each different failure of interleave(...) step by step."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import replay; seen, out = set(), []
    for k, spot, outcome in result["leads"]:
        if outcome not in seen: seen.add(outcome); out.append(dict(title=f"Paused before {os.path.basename(spot.split('  ')[0])}", outcome=outcome, normal=list(result["allowed"]), steps=story(setup, a, b, trace, k, **more)))
    replay.write(out or [dict(title="No failures found", outcome="", normal=[], steps=[])], page)

def _good(out, allowed, ok): return bool(ok(out)) if ok else repr(out) in allowed

def _teardown(teardown, ctx):
    if teardown: teardown(ctx)

def interleave(setup, a, b, observe, trace, teardown=None, block=1.0, limit=400, ok=None, only=None, c=None, fine=False):
    crew = {"A": a, "B": b, **({"C": c} if c else {})}; allowed, first = {}, None
    orders = list(itertools.permutations(crew))
    for order in orders + orders[:1]:
        ctx = setup(); got = {n: _call(crew[n], ctx) for n in order}
        out = repr(observe(ctx, *(got[n] for n in crew))); name = " then ".join(order); _teardown(teardown, ctx)
        if order == orders[0]:
            if first is not None: _steady(first, out); continue
            first = out
        allowed[out] = f"{allowed[out]}, {name}" if out in allowed else name
    if fine: _warm_up(setup, a, trace, teardown)
    leads, tried, blocked, k = [], 0, 0, only or 0
    while k < (limit if only is None else only + 1):
        ctx = setup(); hit, go, res, n = threading.Event(), threading.Event(), {}, [0]; spot = [None]
        def on_line(frame):
            if n[0] == k: spot[0] = _where(frame); hit.set(); go.wait()
            n[0] += 1
        def run_a():
            sys.settrace(_tracer(trace, on_line, fine))
            try: res["a"] = _call(a, ctx)
            finally: sys.settrace(None); hit.set()
        ta = threading.Thread(target=run_a, daemon=True); ta.start(); hit.wait()
        if spot[0] is None: ta.join(); _teardown(teardown, ctx); break
        def others():
            res["b"] = _call(b, ctx)
            if c: res["c"] = _call(c, ctx)
        tb = threading.Thread(target=others, daemon=True)
        tb.start(); tb.join(block); waited = tb.is_alive(); blocked += waited
        go.set(); ta.join(30); tb.join(30); tried += 1
        if ta.is_alive() or tb.is_alive(): leads.append((k, spot[0], "STUCK: a side never finished"))
        else:
            out = observe(ctx, *(res[n.lower()] for n in crew))
            if not _good(out, allowed, ok): leads.append((k, spot[0], repr(out)))
            _teardown(teardown, ctx)
        k += 1
    return dict(kind="two workers", allowed=allowed, leads=leads, tried=tried, blocked=blocked, cut=only is None and k >= limit)

def crash_retry(setup, a, recover, observe, trace, teardown=None, limit=400, ok=None, only=None, fine=False):
    seen = []
    for _ in range(2): ctx = setup(); _call(a, ctx); seen.append(repr(observe(ctx, None, None))); _teardown(teardown, ctx)
    _steady(*seen); allowed = {seen[0]: "one clean run"}
    if fine: _warm_up(setup, a, trace, teardown)
    leads, tried, k = [], 0, only or 0
    while k < (limit if only is None else only + 1):
        ctx = setup(); r, w = os.pipe(); pid = os.fork()
        if pid == 0:
            n = [0]
            def on_line(frame):
                if n[0] == k: os.write(w, _where(frame).encode()); os._exit(9)
                n[0] += 1
            try: sys.settrace(_tracer(trace, on_line, fine)); _call(a, ctx)
            finally: os._exit(0)
        os.close(w); spot = os.read(r, 65536).decode(); os.close(r); os.waitpid(pid, 0)
        last = not spot; spot = spot or "(the end: all work done, but nobody heard)"
        _call(recover, ctx); tried += 1
        out = observe(ctx, None, None)
        if not _good(out, allowed, ok): leads.append((k, spot, repr(out)))
        _teardown(teardown, ctx); k += 1
        if last: break
    return dict(kind="killed, then recovered", allowed=allowed, leads=leads, tried=tried, blocked=0, cut=only is None and k >= limit)

async def _aw(fn, *a):
    v = fn(*a)
    return await v if inspect.isawaitable(v) else v

async def _acall(fn, ctx):
    try: return ("ok", await _aw(fn, ctx))
    except Exception as e: return ("raised", type(e).__name__)

def _awaiting(coro, trace):
    """The deepest project line that this coroutine is waiting on."""
    spot = None
    while coro is not None:
        f = getattr(coro, "cr_frame", None) or getattr(coro, "gi_frame", None)
        if f is not None and any(t in f.f_code.co_filename for t in trace): spot = _where(f)
        coro = getattr(coro, "cr_await", None) or getattr(coro, "gi_yieldfrom", None)
    return spot

@types.coroutine
def _stepped(coro, trace, at):
    """Drive coro. After the k-th wait in project code, run at(k, spot) before going on."""
    k, error = 0, None
    while True:
        try: fut = coro.throw(error) if error is not None else coro.send(None)
        except StopIteration as e: return e.value
        spot, error = _awaiting(coro, trace), None
        try: yield fut
        except BaseException as e: error = e
        if spot:
            if error is None:
                try: yield from at(k, spot).__await__()
                except BaseException as e: error = e
            k += 1

async def _baseline(setup, runs, observe, teardown):
    allowed = {}
    for name, run in runs:
        ctx = await _aw(setup); out = repr(await _aw(observe, ctx, *(await run(ctx))))
        allowed[out] = f"{allowed[out]}, {name}" if out in allowed else name
        if teardown: await _aw(teardown, ctx)
    return allowed

def interleave_async(setup, a, b, observe, trace, teardown=None, block=1.0, limit=400, ok=None, only=None):
    """Like interleave, for asyncio: B runs in full at every point where A really waits."""
    async def ab(c): ra = await _acall(a, c); return ra, await _acall(b, c)
    async def ba(c): rb = await _acall(b, c); return await _acall(a, c), rb
    async def one(k):
        ctx = await _aw(setup); st = dict(spot=None, late=False, tb=None)
        async def at(n, spot):
            if n != k: return
            st["spot"] = spot; st["tb"] = asyncio.ensure_future(_acall(b, ctx))
            done, _ = await asyncio.wait({st["tb"]}, timeout=block); st["late"] = not done
        ra = None
        try:
            ra = await asyncio.wait_for(_stepped(_acall(a, ctx), trace, at), 30)
            if st["tb"]: rb = await asyncio.wait_for(st["tb"], 30); out = await _aw(observe, ctx, ra, rb)
            else: out = None
        except asyncio.TimeoutError: out = "STUCK: a side never finished"
        if teardown: await _aw(teardown, ctx)
        return st["spot"], out, st["late"]
    allowed = asyncio.run(_baseline(setup, (("A then B", ab), ("B then A", ba)), observe, teardown))
    leads, tried, blocked, k = [], 0, 0, only or 0
    while k < (limit if only is None else only + 1):
        spot, out, late = asyncio.run(one(k))
        if spot is None: break
        tried += 1; blocked += late
        if not _good(out, allowed, ok): leads.append((k, spot, repr(out)))
        k += 1
    return dict(kind="two asyncio tasks", allowed=allowed, leads=leads, tried=tried, blocked=blocked, cut=only is None and k >= limit)

def cancel_async(setup, a, recover, observe, trace, teardown=None, limit=400, ok=None, only=None):
    """Cancel A at every point where it really waits (shutdown, timeout, lost client), then recover."""
    async def clean(c): await _acall(a, c); return None, None
    async def one(k):
        ctx = await _aw(setup); st = dict(spot=None)
        async def at(n, spot):
            if n == k: st["spot"] = spot; raise asyncio.CancelledError
        try: await _stepped(_acall(a, ctx), trace, at)
        except asyncio.CancelledError: pass
        out = None
        if st["spot"]: await _acall(recover, ctx); out = await _aw(observe, ctx, None, None)
        if teardown: await _aw(teardown, ctx)
        return st["spot"], out
    allowed = asyncio.run(_baseline(setup, (("one clean run", clean),), observe, teardown))
    leads, tried, k = [], 0, only or 0
    while k < (limit if only is None else only + 1):
        spot, out = asyncio.run(one(k))
        if spot is None: break
        tried += 1
        if not _good(out, allowed, ok): leads.append((k, spot, repr(out)))
        k += 1
    return dict(kind="cancelled, then recovered", allowed=allowed, leads=leads, tried=tried, blocked=0, cut=only is None and k >= limit)

def text(r):
    out = [f"{r['kind']}: {r['tried']} gaps tried, {len(r['leads'])} gave a bad outcome"
           + (f", {r['blocked']} made the other side wait" if r["blocked"] else "") + (" (stopped at the limit)" if r["cut"] else "")]
    out += [f"  normal   {name}: {o}" for o, name in r["allowed"].items()]
    groups = {}
    for k, spot, o in r["leads"]: groups.setdefault(o, []).append((k, spot))
    for o, hits in groups.items():
        lines = {}
        for k, spot in hits: lines.setdefault(spot, k)
        items = list(lines.items())
        out += [f"  LEAD     {o}", f"           at {len(items)} place(s). Replay one with only=<number>:"]
        shown = items if len(items) <= 5 else items[:4] + [(None, None)] + items[-1:]
        out += [f"             {k:>4}  {spot}" if spot else "              ..." for spot, k in shown]
    if not r["tried"]: out.append("  NOTHING WAS TESTED: no traced code was reached. Check `trace` and `only`.")
    return "\n".join(out)

def report(r):
    print(text(r)); return bool(r["leads"])

def check(r):
    if r["leads"] or not r["tried"]: raise AssertionError("\n" + text(r))

def _selfcheck():
    import tempfile
    class Box: pass
    def setup(): c = Box(); c.n = 0; c.lock = threading.Lock(); return c
    def bad(c):
        seen = c.n
        c.n = seen + 1
    def good(c):
        with c.lock:
            seen = c.n
            c.n = seen + 1
    see = lambda c, ra, rb: c.n
    me = [os.path.basename(__file__)]
    one = interleave(setup, bad, bad, see, me); two = interleave(setup, good, good, see, me, block=.2)
    ok = bool(one["leads"]) and not two["leads"] and two["tried"] > 0
    if hasattr(os, "fork"):
        def send(p):
            with open(p, "a") as f: f.write("sent ")
            done = True
        read = lambda p, ra, rb: open(p).read() if os.path.exists(p) else ""
        three = crash_retry(lambda: tempfile.mktemp(), send, send, read, me)
        ok = ok and any(out == "'sent sent '" for _, _, out in three["leads"])
    async def nap(): await asyncio.sleep(0)
    async def abad(c): seen = c.n; await nap(); c.n = seen + 1
    async def agood(c):
        async with c.al: seen = c.n; await nap(); c.n = seen + 1
    async def two_steps(c): c.n += 1; await nap(); c.n += 1
    def asetup(): c = Box(); c.n = 0; c.al = asyncio.Lock(); return c
    four = interleave_async(asetup, abad, abad, see, me); five = interleave_async(asetup, agood, agood, see, me, block=.1)
    six = cancel_async(asetup, two_steps, lambda c: None, see, me)
    ok = ok and bool(four["leads"]) and five["tried"] > 0 and not five["leads"] and [x[2] for x in six["leads"]] == ["1"]
    k = one["leads"][0][0]
    ok = ok and interleave(setup, bad, bad, see, me, only=k)["leads"] == [one["leads"][0]]
    def oneline(c): c.n += 1
    see3 = lambda c, ra, rb, rc: c.n
    ok = ok and not interleave(setup, oneline, oneline, see, me)["leads"] and bool(interleave(setup, oneline, oneline, see, me, fine=True)["leads"])
    ok = ok and bool(interleave(setup, bad, good, see3, me, c=good)["leads"]) and not interleave(setup, good, good, see3, me, c=good, block=.2)["leads"]
    print("self-check passed" if ok else "SELF-CHECK FAILED: do not trust results on this machine"); return ok

if __name__ == "__main__": sys.exit(0 if _selfcheck() else 1)
