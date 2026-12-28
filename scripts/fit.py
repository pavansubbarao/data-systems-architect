#!/usr/bin/env python3
"""Shard it, cache it, or leave it alone? Answers from your own traffic, not from advice.

    python fit.py shard requests.csv --keys customer_id,order_id,region --shards 16
    python fit.py cache requests.csv --key product_id --load-ms 40
    python fit.py load --rate 800 --work-ms 9 --workers 8 --outage-s 120
    python fit.py floor --measured-ms 900 --km 6000 --trips 7 --mb 0.2

shard and cache read a file with one row per request: CSV with a header, or JSON lines. Columns:
the keys you name, and if you have them op (read or write), time (seconds), txn (requests that
must succeed together share one value). An access log or a day of query logs is enough.
A key may be a pair: --keys tenant+user.

shard   For each key: how uneven the split is, which requests must ask every shard, which
        transactions are torn apart, and the number of machines after which adding more is useless.
cache   Hit rate for every cache size at once, how old the answers get for each time limit, how
        hard the database is hit when the cache is empty, and whether to have a cache at all.
load    Waiting time as machines get busy, and how long a backlog lasts after a stop.
floor   The least time that light, wires and disks allow, against what you measured.

--json for programs. The file never leaves this machine. Results describe this file only: use a
busy day, and say so when you quote them.
"""
import argparse, bisect, collections, csv, hashlib, heapq, json, math, os, sys

class Stop(Exception): pass
def rows(path):
    try: f = open(path, encoding="utf-8", errors="replace", newline="")
    except OSError as e: raise Stop(str(e))
    with f:
        first = f.read(1); f.seek(0)
        R = [json.loads(l) for l in f if l.strip()] if first in "{" and first else list(csv.DictReader(f))
    if not R: raise Stop("The file has no rows.")
    return R
def value(r, key):
    v = ["" if r.get(k) is None else str(r[k]) for k in key.split("+")]; return "\x1f".join(v) if all(v) else None
def is_write(r): return str(r.get("op", "read")).lower() in ("write", "w", "set", "insert", "update", "delete", "put", "post", "add", "incr", "cas", "replace")
def when(r):
    try: return float(r["time"])
    except (KeyError, TypeError, ValueError): return None
def home(v, n): return int.from_bytes(hashlib.blake2b(v.encode(), digest_size=8).digest(), "big") % n
pc = lambda x: f"{100 * x:.1f}%" if x >= .001 or x == 0 else "<0.1%"

def shard(R, keys, n, window=60):
    known = set(R[0]); out = []
    for key in keys:
        if miss := [k for k in key.split("+") if k not in known]: raise Stop(f"No column {', '.join(miss)}. The file has: {', '.join(sorted(known))}")
        V = [value(r, key) for r in R]; size = collections.Counter(v for v in V if v); blind = sum(v is None for v in V); total = len(R); top = size.most_common(1)[0] if size else ("", 0)
        def load(m):
            """Work on each of m machines. A request without the key costs every machine."""
            b = [blind] * m
            for v, c in size.items(): b[home(v, m)] += c
            return b
        L = load(n); fullest = max(L); speed = {}; m = 1
        while m <= 1024: speed[m] = total / max(load(m)); m *= 2
        best = max(speed.values()); enough = next(m for m, s in speed.items() if s >= .9 * best); ceiling = 1 / max((top[1] + blind) / total, 1e-9)
        T = collections.defaultdict(set); tw = collections.defaultdict(bool)
        for r, v in zip(R, V):
            if r.get("txn"): T[r["txn"]].add(home(v, n) if v else -1); tw[r["txn"]] |= is_write(r)
        multi = [t for t in T if tw[t]]; torn = sum(len(T[t]) > 1 or -1 in T[t] for t in multi) / len(multi) if multi else None
        t = [when(r) for r in R]; burst = None
        if None not in t:
            W = collections.defaultdict(collections.Counter); t0 = min(t)
            for x, v in zip(t, V):
                if v: W[int((x - t0) // window)][home(v, n)] += 1
            busy = max(W.values(), key=lambda c: sum(c.values()), default=None)
            if busy and sum(busy.values()) >= 20 * n: burst = max(busy.values()) * n / sum(busy.values())
        out.append(dict(key=key, values=len(size), biggest=top[0].replace("\x1f", "+")[:40], biggest_share=top[1] / total, no_key=blind / total, fullest_vs_average=fullest * n / sum(L), speedup=total / fullest, best_possible=ceiling, machines_that_help=enough, torn=torn, burst=burst))
    out.sort(key=lambda r: (-(r["speedup"] * (1 - .5 * (r["torn"] or 0)))))
    return dict(requests=len(R), shards=n, keys=out)

def shard_text(r):
    n = r["shards"]; L = [f"{r['requests']} requests, {n} shards. The perfect answer would be {n} times one machine.", ""]
    for k in r["keys"]:
        L += [f"{k['key']}: {k['speedup']:.1f} times one machine"]
        L += [f"  uneven      the fullest shard does {k['fullest_vs_average']:.1f} times the average" + (f"; in the busiest minute {k['burst']:.1f} times" if k["burst"] else "")]
        L += [f"  biggest     {k['biggest']!r} alone is {pc(k['biggest_share'])} of all requests, of {k['values']} different values"]
        L += [f"  ask all     {pc(k['no_key'])} of requests do not carry this key, so every shard must answer them"] if k["no_key"] else []
        L += [f"  torn apart  {pc(k['torn'])} of writing transactions would touch more than one shard"] if k["torn"] is not None else ["  torn apart  unknown: add a txn column"]
        L += [f"  ceiling     no number of machines gives more than {k['best_possible']:.1f} times; {k['machines_that_help']} already give 90% of what this split reaches"]
    b = r["keys"][0]; L += ["", f"Best of these: {b['key']}."]
    if b["speedup"] < 2: L.append("It gives less than two machines' worth. Do not shard on this; a bigger machine is cheaper and keeps your transactions.")
    if b["torn"] and b["torn"] > .05: L.append("More than 5% of the writing transactions would need two shards. Each one is a new way to fail halfway. Change the design or the key first.")
    if b["biggest_share"] > 1 / n: L.append("One value is bigger than a whole shard. No hash can split it: give it sub-keys, cache it, or its own machine.")
    L.append("Before all that: how long until ONE machine is full? If the answer is years, stop here."); return "\n".join(L)

class Marks:
    """How many marked places lie after a given one. Adding, removing and counting take log time."""
    def __init__(self, n): self.a, self.n, self.sum = [0] * (n + 1), n, 0
    def add(self, i, d):
        self.sum += d; i += 1
        while i <= self.n: self.a[i] += d; i += i & -i
    def after(self, i):
        s, i = 0, i + 1
        while i > 0: s += self.a[i]; i -= i & -i
        return self.sum - s
def depths(ops):
    """For each read: how deep its key lies in a last-used-first list. A cache of size s holds it when the depth is at most s.
    A deleted entry leaves an empty place that the next arrival fills, exactly as in a real cache."""
    m, last, holes, out = Marks(len(ops)), {}, [], []
    for i, (k, w) in enumerate(ops):
        p = last.pop(k, None)
        if w:
            if p is not None: heapq.heappush(holes, -p)
            continue
        out.append(None if p is None else m.after(p) + 1)
        if holes and (p is None or -holes[0] > p):
            m.add(-heapq.heappop(holes), -1)
            if p is not None: heapq.heappush(holes, -p)
        elif p is not None: m.add(p, -1)
        m.add(i, 1); last[k] = i
    return out

def cache(R, key, load_ms=50, limit=400_000):
    if any(k not in R[0] for k in key.split("+")): raise Stop(f"No column {key}. The file has: {', '.join(sorted(R[0]))}")
    ops = [(value(r, key), is_write(r), when(r)) for r in R]; ops = [o for o in ops if o[0]]; every = 1
    while len(ops) / every > limit: every *= 2
    if every > 1: ops = [o for o in ops if home(o[0], 1 << 20) % every == 0]                   # keep whole keys, so each one's story stays complete
    reads = sum(not w for _, w, _ in ops)
    if not reads: raise Stop("No reads in this file.")
    D = sorted(d for d in depths([(k, w) for k, w, _ in ops]) if d); distinct = len({k for k, _, _ in ops}); hit = lambda s: bisect.bisect_right(D, s) / reads
    sizes, s = [], 1
    while s < distinct: sizes.append(s); s = max(s + 1, int(s * 2))
    sizes.append(distinct); curve = [dict(size=s * every, hit=hit(s)) for s in sizes]; best = hit(distinct)
    knee = next((c["size"] for c in curve if c["hit"] >= .9 * best), distinct * every)
    first = len({k for k, w, _ in ops if not w}) / reads; ttl, herd = [], None
    if all(t is not None for _, _, t in ops):
        ops.sort(key=lambda o: o[2]); span = ops[-1][2] - ops[0][2]
        for T in (1, 10, 60, 300, 3600, 86400):
            if T > max(span * 2, 1): break
            at, wrote, ok, old = {}, {}, 0, 0
            for k, w, t in ops:
                if w: wrote[k] = t
                elif k in at and t - at[k] < T: ok += 1; old += wrote.get(k, -1e18) > at[k]
                else: at[k] = t
            ttl.append(dict(seconds=T, hit=ok / reads, old=old / reads))
        ready, wait, worst, cur = {}, 0, 0, collections.Counter()
        for k, w, t in ops:                                                                       # delete on write, and each miss takes load_ms
            if w: ready.pop(k, None); cur.pop(k, None)
            elif k not in ready: ready[k] = t + load_ms / 1000; cur[k] = 1
            elif t < ready[k]: wait += 1; cur[k] += 1; worst = max(worst, cur[k])
        herd = dict(extra_loads=wait / reads, worst=worst)
    T_ = [t for *_, t in ops if t is not None]; return dict(span=max(T_) - min(T_) if T_ else 0, reads=reads, writes=len(ops) - reads, keys=distinct * every, sampled=every, curve=curve, best=best, size=knee, cold=1 / max(1 - hit(max(1, knee // every)), 1 / reads), first=first, ttl=ttl, herd=herd, load_ms=load_ms)

def cache_text(r):
    L = [f"{r['reads']} reads and {r['writes']} writes over {r['keys']} keys" + (f" (estimated from 1 key in {r['sampled']})" if r["sampled"] > 1 else "") + ".", "", "  entries kept   reads answered by the cache"]; C = r["curve"]
    L += [f"  {c['size']:>12}   {pc(c['hit']):>6}  {'#' * round(40 * c['hit'])}" for c in (C if len(C) <= 14 else C[::-(-len(C) // 14)] + ([C[-1]] if (len(C) - 1) % -(-len(C) // 14) else []))]
    L += ["", f"  ceiling      {pc(r['best'])}, with endless memory. {pc(r['first'])} of reads are the first of their key; writes take the rest away.", f"  enough       {r['size']} entries give 90% of that", f"  empty cache  the database then gets {r['cold']:.1f} times its normal reads. It must survive that, or the cache is not a help but a crutch"]
    if r["ttl"]:
        L += ["", "  If you only set a time limit, and never delete on a write:"] + [f"  {t['seconds']:>8} s    {pc(t['hit']):>6} from the cache, {pc(t['old'])} of all reads get an old value" for t in r["ttl"]]
        L += [f"  stampede     while one caller loads for {r['load_ms']:g} ms, up to {r['herd']['worst']} ask for the same key; {pc(r['herd']['extra_loads'])} of reads load for nothing unless the others wait"]
    else: L += ["  Add a time column to see old values and stampedes."]
    L.append("")
    if r["first"] > .5 and r["span"] < 86400: L.append("Verdict: this file is too short. More than half of the reads are the first of their key, perhaps only because the file has just begun. Use a whole busy day.")
    elif r["best"] < .3: L.append("Verdict: delete the idea. Even endless memory answers too few reads.")
    elif r["cold"] > 5: L.append(f"Verdict: it helps, and that is the danger. After a restart the database gets {r['cold']:.0f} times the load. Decide now how you warm it, limit it, or run without it.")
    else: L.append("Verdict: it helps a little. First ask whether an index or a replica removes the need: a cache is one more copy that can be wrong.")
    L.append("Then test the copy itself: wire_test.py with --also, a reader against a writer."); return "\n".join(L)

def load(rate, work_ms, workers, outage_s=0, retries=0):
    cap = workers * 1000 / work_ms; use = rate / cap; r = dict(capacity=cap, use=use)
    if use < 1:
        a = rate * work_ms / 1000; b = 1.0
        for i in range(1, workers + 1): b = a * b / (i + a * b)                                    # Erlang B, then C
        p = b / (1 - use * (1 - b)); r["wait_ms"] = p * work_ms / (workers * (1 - use)); r["must_wait"] = p
        r["p99_ms"] = max(0, math.log(max(p, 1e-12) / .01) * work_ms / (workers * (1 - use)))
    if outage_s:
        r["backlog"] = rate * outage_s; push = rate * (1 + retries); r["drain_s"] = r["backlog"] / (cap - rate) if cap > rate else None; r["with_retries"] = push / cap
    return r
def load_text(r, o):
    L = [f"Together the workers can do {r['capacity']:.0f} a second. You ask for {o.rate:g}: {pc(r['use'])} busy."]
    if r["use"] >= 1: L.append("The queue grows for ever. No setting helps: less work, faster work, or more workers.")
    else: L += [f"  waiting before work starts: {r['wait_ms']:.1f} ms on average, {r['p99_ms']:.0f} ms for the unlucky 1 in 100", f"  one worker fewer: " + ("too few, the queue never ends" if o.rate >= (o.workers - 1) * 1000 / o.work_ms else f"{load(o.rate, o.work_ms, o.workers - 1)['p99_ms']:.0f} ms for the unlucky 1 in 100")]
    if o.outage_s: L += [f"  after a stop of {o.outage_s:g} s, {r['backlog']:.0f} requests wait. " + (f"Clearing them takes {r['drain_s']:.0f} s, if nobody retries" if r["drain_s"] else "They are never cleared")] + ([f"  with {o.retries:g} retries per request the demand is {r['with_retries']:.1f} times what you can do: " + ("it stays down after the cause is gone" if r["with_retries"] >= 1 else "it recovers")] if o.retries else [])
    L.append("Assumes arrivals at random and one shared queue. Real traffic comes in bursts, so real waits are longer."); return "\n".join(L)

def floor(o):
    p = dict(distance=o.trips * 2 * o.km / 200.0, wire=o.mb * 8 / o.mbit * 1000, disk=o.disk_reads * o.disk_ms, work=o.cpu_ms); t = sum(p.values()); return dict(parts=p, floor_ms=t, measured_ms=o.measured_ms, times=o.measured_ms / t if t else None, one_trip=t - p["distance"] + 2 * o.km / 200.0)
def floor_text(r, o):
    say = dict(distance=f"{o.trips:g} round trips over {o.km:g} km of glass", wire=f"{o.mb:g} MB at {o.mbit:g} Mbit/s", disk=f"{o.disk_reads:g} disk reads", work="computing"); L = [f"Nature needs {r['floor_ms']:.1f} ms. You take {r['measured_ms']:g} ms: {r['times']:.0f} times more." if r["times"] else "Give at least one of --km, --mb, --disk-reads, --cpu-ms."]
    L += [f"  {v:8.1f} ms  {say[k]}" for k, v in sorted(r["parts"].items(), key=lambda x: -x[1]) if v]
    if o.trips > 1 and o.km: L.append(f"  With one trip in place of {o.trips:g}, nature needs {r['one_trip']:.1f} ms.")
    L.append("Near 1: only another place or less data can help. Near 10: count trips and queues. Near 100 or more: most of it is waiting or habit. Go and look." ); return "\n".join(L)

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); S = p.add_subparsers(dest="what", required=True); add = lambda n: S.add_parser(n)
    a = add("shard"); a.add_argument("file"); a.add_argument("--keys", required=True); a.add_argument("--shards", type=int, default=8)
    b = add("cache"); b.add_argument("file"); b.add_argument("--key", required=True); b.add_argument("--load-ms", type=float, default=50)
    c = add("load"); [c.add_argument("--" + n, type=t, required=True) for n, t in (("rate", float), ("work-ms", float), ("workers", int))]; c.add_argument("--outage-s", type=float, default=0); c.add_argument("--retries", type=float, default=0)
    d = add("floor"); d.add_argument("--measured-ms", type=float, required=True); [d.add_argument("--" + n, type=float, default=v) for n, v in (("km", 0), ("trips", 1), ("mb", 0), ("mbit", 1000), ("disk-reads", 0), ("disk-ms", .1), ("cpu-ms", 0))]
    for x in (a, b, c, d): x.add_argument("--json", action="store_true")
    o = p.parse_args()
    try:
        if o.what == "shard": r = shard(rows(o.file), o.keys.split(","), o.shards); t = shard_text(r)
        elif o.what == "cache": r = cache(rows(o.file), o.key, o.load_ms); t = cache_text(r)
        elif o.what == "load":
            if min(o.rate, o.work_ms, o.workers) <= 0: raise Stop("Rate, work and workers must be more than zero.")
            r = load(o.rate, o.work_ms, o.workers, o.outage_s, o.retries); t = load_text(r, o)
        else: r = floor(o); t = floor_text(r, o)
    except (Stop, json.JSONDecodeError) as e: print(e, file=sys.stderr); sys.exit(2)
    print(json.dumps(r, indent=1) if o.json else t)
if __name__ == "__main__": main()
