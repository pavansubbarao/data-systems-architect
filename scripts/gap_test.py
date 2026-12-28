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

Default rule. interleave: an outcome is good when it equals A-then-B or B-then-A.
crash_retry and cancel_async: when it equals one clean run. The last gap in crash_retry is
"A finished but nobody heard". If work may be picked up later (a lease, a retry), make
`recover` go on until everything has settled, or you get false leads.

In a test suite: check(interleave(...)) raises AssertionError with the report, and also when
nothing was tested. Results are plain dicts, so json.dumps works for CI.

Run it only on a local, throwaway copy and database. crash_retry needs Linux, macOS or WSL.
It covers one pause per run. It does not cover three-way races or a race inside one line.
A lead still needs the kill questions in find.md. No lead does not mean no bug.
"""
import asyncio, inspect, linecache, os, sys, threading, types

def _call(fn, ctx):
    try: return ("ok", fn(ctx))
    except Exception as e: return ("raised", type(e).__name__)

def _tracer(trace, on_line):
    def local(frame, event, arg):
        if event == "line": on_line(frame)
        return local
    def glob(frame, event, arg):
        return local if any(t in frame.f_code.co_filename for t in trace) else None
    return glob

def _where(frame):
    f, n = frame.f_code.co_filename, frame.f_lineno
    return f"{f}:{n} ({frame.f_code.co_name})  {linecache.getline(f, n).strip()[:80]}"

def _good(out, allowed, ok): return bool(ok(out)) if ok else repr(out) in allowed

def _teardown(teardown, ctx):
    if teardown: teardown(ctx)

def interleave(setup, a, b, observe, trace, teardown=None, block=1.0, limit=400, ok=None, only=None):
    allowed = {}
    for name, order in (("A then B", (a, b)), ("B then A", (b, a))):
        ctx = setup(); first = _call(order[0], ctx); second = _call(order[1], ctx)
        ra, rb = (first, second) if order[0] is a and name == "A then B" else (second, first)
        out = repr(observe(ctx, ra, rb)); allowed[out] = f"{allowed[out]}, {name}" if out in allowed else name
        _teardown(teardown, ctx)
    leads, tried, blocked, k = [], 0, 0, only or 0
    while k < (limit if only is None else only + 1):
        ctx = setup(); hit, go, res, n = threading.Event(), threading.Event(), {}, [0]; spot = [None]
        def on_line(frame):
            if n[0] == k: spot[0] = _where(frame); hit.set(); go.wait()
            n[0] += 1
        def run_a():
            sys.settrace(_tracer(trace, on_line))
            try: res["a"] = _call(a, ctx)
            finally: sys.settrace(None); hit.set()
        ta = threading.Thread(target=run_a, daemon=True); ta.start(); hit.wait()
        if spot[0] is None: ta.join(); _teardown(teardown, ctx); break
        tb = threading.Thread(target=lambda: res.__setitem__("b", _call(b, ctx)), daemon=True)
        tb.start(); tb.join(block); waited = tb.is_alive(); blocked += waited
        go.set(); ta.join(30); tb.join(30); tried += 1
        if ta.is_alive() or tb.is_alive(): leads.append((k, spot[0], "STUCK: a side never finished"))
        else:
            out = observe(ctx, res["a"], res["b"])
            if not _good(out, allowed, ok): leads.append((k, spot[0], repr(out)))
            _teardown(teardown, ctx)
        k += 1
    return dict(kind="two workers", allowed=allowed, leads=leads, tried=tried, blocked=blocked, cut=only is None and k >= limit)

def crash_retry(setup, a, recover, observe, trace, teardown=None, limit=400, ok=None, only=None):
    ctx = setup(); _call(a, ctx); allowed = {repr(observe(ctx, None, None)): "one clean run"}; _teardown(teardown, ctx)
    leads, tried, k = [], 0, only or 0
    while k < (limit if only is None else only + 1):
        ctx = setup(); r, w = os.pipe(); pid = os.fork()
        if pid == 0:
            n = [0]
            def on_line(frame):
                if n[0] == k: os.write(w, _where(frame).encode()); os._exit(9)
                n[0] += 1
            try: sys.settrace(_tracer(trace, on_line)); _call(a, ctx)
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
    print("self-check passed" if ok else "SELF-CHECK FAILED: do not trust results on this machine"); return ok

if __name__ == "__main__": sys.exit(0 if _selfcheck() else 1)
