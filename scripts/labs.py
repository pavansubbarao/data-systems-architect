#!/usr/bin/env python3
"""Small experiments that make each principle visible. Standard library only, nothing leaves this machine.

    python labs.py              list the labs
    python labs.py lost-update  run one
    python labs.py all          run every lab and check it still shows what it claims

These are models, except lost-update and restore, which use a real SQLite database.
Change the numbers at the top of a lab to match your own system.
"""
import os, random, sqlite3, sys, tempfile, threading

def tail():
    "P01 One slow call in a hundred, many calls per page"
    calls, slow, pages = 100, 0.01, 20000
    rng = random.Random(1)
    hit = sum(any(rng.random() < slow for _ in range(calls)) for _ in range(pages)) / pages
    print(f"{calls} calls per page, each slow {slow:.0%} of the time: {hit:.0%} of pages are slow")
    return hit > 0.6

def storm(retries="all", drop_dead=False, seconds=90):
    """Requests per second against a server that can do 300. The network is out from second 10 to 20.
    A request is given up after 1 second. retries: 'all' = one retry each, or a share such as 0.05."""
    can, load, queue, again, good = 300, 280, [], 0, []
    for t in range(seconds):
        new = load + again; queue.append([t, new])
        budget = 0 if 10 <= t < 20 else can; ok = 0
        while budget and queue:
            born, n = queue[0]
            if drop_dead and born < t: queue.pop(0); continue
            k = min(n, budget); budget -= k; ok += k if born == t else 0
            queue[0][1] -= k
            if not queue[0][1]: queue.pop(0)
        lost = new - min(ok, new); want = min(lost, load)
        again = want if retries == "all" else min(want, int(load * retries)); good.append(min(ok, load))
    return good

def retry_storm():
    "P08 The network heals after 10 seconds. Does the system?"
    T = 3600
    rows = [("one retry for every failure", storm("all", False, T)), ("retries capped at 5%", storm(0.05, False, T)),
            ("drop work nobody waits for", storm("all", True, T)), ("cap and drop", storm(0.05, True, T))]
    for name, g in rows:
        back = next((t - 20 for t in range(20, len(g)) if min(g[t:]) >= 280), None)
        print(f"  {name:28} " + (f"healthy {back} seconds after the network returns" if back is not None else f"still down {len(g) - 20} seconds later"))
    print("The outage was the trigger. The retries are the reason it stays down.")
    return rows[0][1][-1] == 0 and rows[3][1][-1] >= 280

def move():
    "P06 Add one server to ten: how many keys move?"
    n = 100000
    mod = sum(k % 10 != k % 11 for k in range(n)) / n
    parts = 1024; own = [p % 10 for p in range(parts)]; take = parts // 11
    moved = set(random.Random(2).sample(range(parts), take)); fixed = sum(k % parts in moved for k in range(n)) / n
    print(f"hash modulo server count: {mod:.0%} of keys move. {parts} fixed partitions: {fixed:.0%} move")
    return mod > 0.8 and fixed < 0.12

def hot():
    "P06 Hashing spreads keys, not fame"
    rng = random.Random(3); shards = [0] * 10; split = [0] * 10
    for i in range(100000):
        key = "star" if rng.random() < 0.3 else f"user{rng.randrange(50000)}"
        shards[hash_(key) % 10] += 1
        split[hash_(key + (f"#{i % 20}" if key == "star" else "")) % 10] += 1
    print(f"one key has 30% of traffic. busiest shard: {max(shards)/1e4:.1f}x the average; with 20 sub-keys: {max(split)/1e4:.1f}x")
    return max(shards) > 3 * 1e4 and max(split) < max(shards) / 1.5

def hash_(s):
    import hashlib
    return int(hashlib.md5(s.encode()).hexdigest(), 16)

def lost_update():
    "P07 Two workers add 1, really, in SQLite"
    d = tempfile.mkdtemp(); p = os.path.join(d, "x.db"); N = 200
    def run(safe):
        c = sqlite3.connect(p); c.executescript("drop table if exists t; create table t(n int); insert into t values(0)"); c.close()
        gate = threading.Barrier(2)
        def work():
            c = sqlite3.connect(p, timeout=30, isolation_level=None)
            for _ in range(N):
                gate.wait()
                if safe: c.execute("update t set n = n + 1")
                else:
                    seen = c.execute("select n from t").fetchone()[0]; gate.wait(); c.execute("update t set n = ?", (seen + 1,))
            c.close()
        ts = [threading.Thread(target=work) for _ in range(2)]; [t.start() for t in ts]; [t.join() for t in ts]
        c = sqlite3.connect(p); n = c.execute("select n from t").fetchone()[0]; c.close(); return n
    bad, good = run(False), run(True)
    print(f"expected {2*N}. read then write: {bad}. one atomic update: {good}")
    return bad < 2 * N and good == 2 * N

def fencing():
    "P08 A lock holder freezes, wakes up and writes"
    def world(check):
        seen, data = 0, None
        for token, value in ((34, "worker B"), (33, "worker A, who overslept")):
            if check and token < seen: continue
            seen, data = max(seen, token), value
        return data
    print(f"without tokens the file ends up from: {world(False)}. with tokens: {world(True)}")
    return world(False) != world(True) == "worker B"

def twice():
    "P11 The same event arrives twice"
    events = [("e1", 50), ("e2", 20), ("e1", 50)]
    plain = sum(v for _, v in events); seen, once = set(), 0
    for i, v in events:
        if i not in seen: seen.add(i); once += v
    print(f"true total 70. added blindly: {plain}. remembering event IDs: {once}")
    return plain == 120 and once == 70

def restore():
    "P12 A backup job that fails quietly, in SQLite"
    d = tempfile.mkdtemp(); live = os.path.join(d, "live.db")
    c = sqlite3.connect(live); c.execute("create table orders(id int)"); c.executemany("insert into orders values(?)", [(i,) for i in range(500)]); c.commit()
    good = os.path.join(d, "good.bak"); b = sqlite3.connect(good); c.backup(b); b.close(); c.close()
    bad = os.path.join(d, "bad.bak"); open(bad, "w").close()
    def drill(path):
        try:
            r = sqlite3.connect(path); return r.execute("select count(*) from orders").fetchone()[0]
        except sqlite3.Error as e: return f"cannot be restored ({e})"
    print(f"both files exist, so a check for 'is there a backup?' passes twice.\n  restore and count, file 1: {drill(good)} rows\n  restore and count, file 2: {drill(bad)}")
    return drill(good) == 500 and isinstance(drill(bad), str)

LABS = {"tail": tail, "retry-storm": retry_storm, "move": move, "hot-key": hot, "lost-update": lost_update, "fencing": fencing, "twice": twice, "restore": restore}

if __name__ == "__main__":
    want = sys.argv[1] if len(sys.argv) > 1 else ""
    if want != "all" and want not in LABS:
        print(__doc__); [print(f"  {k:12} {f.__doc__}") for k, f in LABS.items()]; sys.exit(1 if want else 0)
    failed = []
    for k in (LABS if want == "all" else [want]):
        print(f"\n[{k}] {LABS[k].__doc__}"); failed += [] if LABS[k]() else [k]
    if failed: sys.exit(f"\nThese labs no longer show what they claim: {failed}")
