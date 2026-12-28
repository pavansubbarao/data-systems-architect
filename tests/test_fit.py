"""The arithmetic behind sharding, caching and queues, checked against plain simulations."""
import collections, heapq, json, os, random, subprocess, sys
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"); sys.path.insert(0, S)
import fit
def run(*a): p = subprocess.run([sys.executable, os.path.join(S, "fit.py"), *map(str, a)], capture_output=True, text=True); return p.returncode, p.stdout, p.stderr
def real_cache(ops, size):
    c, hits = collections.OrderedDict(), 0
    for k, w in ops:
        if w: c.pop(k, None)
        elif k in c: hits += 1; c.move_to_end(k)
        else:
            if len(c) >= size: c.popitem(last=False)
            c[k] = 1
    return hits
def test_one_pass_gives_every_cache_size():
    for seed in range(120):
        random.seed(seed); n = random.randint(2, 25); ops = [(random.randint(0, n), random.random() < .25) for _ in range(300)]; D = [d for d in fit.depths(ops) if d]
        for size in range(1, n + 2): assert sum(d <= size for d in D) == real_cache(ops, size)
def test_waiting_time():
    random.seed(3); lam, mu, free, t, W = .8 * 8 / 9, 1 / 9, [0.0] * 8, 0.0, []
    for _ in range(150000): t += random.expovariate(lam); f = heapq.heappop(free); s = max(t, f); W.append(s - t); heapq.heappush(free, s + random.expovariate(mu))
    r = fit.load(lam * 1000, 9, 8); W.sort(); assert abs(sum(W) / len(W) - r["wait_ms"]) < .3 and abs(W[int(.99 * len(W))] - r["p99_ms"]) < 3
def write(p, rows): p.write_text("\n".join(json.dumps(r) for r in rows)); return p
def test_shard_key_that_spreads_but_tears(tmp_path):
    random.seed(1); R = []
    for i in range(6000): c = random.randrange(400); R += [dict(op="write", txn=i, customer_id=c, order_id=i, time=i), dict(op="write", txn=i, customer_id=c, order_id=None if i % 5 == 0 else i + 10**6, time=i)]
    code, out, _ = run("shard", write(tmp_path / "t.jsonl", R), "--keys", "order_id,customer_id", "--shards", 8, "--json"); k = {x["key"]: x for x in json.loads(out)["keys"]}; assert code == 0 and list(k)[0] == "customer_id"
    assert k["customer_id"]["torn"] == 0 and k["order_id"]["torn"] > .8 and abs(k["order_id"]["no_key"] - .1) < .01 and k["order_id"]["best_possible"] < 11
def test_one_giant_cannot_be_split(tmp_path):
    R = [dict(t=1 if i % 2 else i) for i in range(4000)]; _, out, _ = run("shard", write(tmp_path / "t.jsonl", R), "--keys", "t", "--shards", 16); assert "more than 2.0 times" in out and "No hash can split it" in out and "Do not shard" in out
def test_old_answers_and_missing_columns(tmp_path):
    f = write(tmp_path / "c.jsonl", [dict(time=t, op="write" if t % 10 == 5 else "read", k="a") for t in range(100)]); r = json.loads(run("cache", f, "--key", "k", "--json")[1]); T = {x["seconds"]: x for x in r["ttl"]}
    assert T[1]["old"] == 0 and T[60]["old"] > .5 and r["best"] == 79 / 90; assert run("cache", f, "--key", "nope")[0] == 2 and run("shard", f, "--keys", "nope")[0] == 2
def test_floor(): assert abs(json.loads(run("floor", "--measured-ms", 900, "--km", 6000, "--trips", 7, "--json")[1])["floor_ms"] - 420) < 1e-6
