#!/usr/bin/env python3
"""Look at ONE change, before it is merged: does it add a bug that needs bad timing to appear?

    python before_merge.py                      your work against the main branch
    python before_merge.py path/to/project --base HEAD~1

It recovers the project's design twice, before and after the change, and tells you only what is
different: the questions this change adds, and the ones it closes. Old trouble is left alone.
Nothing has to be running. It never changes the project and sends nothing anywhere.

First come the alerts: simple shapes that are often wrong. They miss most real races, because those
hide in what the code means. So then comes a brief: each changed function that saves data, who else
saves the same thing, what protects it, and what to ask. Read that code, or let an AI read it.

A line here is a question, not a verdict. `wire_test.py` answers it by running the real program.

  --base REF     compare with this commit or branch (default: where you left main or master)
  --all          also the weaker questions (score below 5)
  --top N        show at most N (default 3)
  --brief N      describe at most N changed functions that save data (default 5, 0 for none)
  --json         machine-readable

Exit code 0: no alert. 1: an alert. 2: could not look.
Needs git, and: pip install -r requirements.txt
"""
import argparse, collections, glob, hashlib, json, os, re, shutil, subprocess, sys, tarfile, tempfile, io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import survey
from survey import Project, at, label, oneline, route, text_sha, where, why

STORY = {   # what somebody notices, and the usual cure
    "pair": ("Two of these at the same moment can both act on the same old answer. One change is lost, or a rule is broken.", "Do it in one conditional statement, or take the lock before reading."),
    "several writes, no transaction": ("If the program stops in the middle (a deploy, a crash, lost power), only half of it is saved.", "Put the writes in one transaction."),
    "two stores, one after the other": ("One place is updated. If the program stops before the other, they disagree from then on.", "Save the intent with the data, and let a worker carry it out (outbox)."),
    "a copy nobody refreshes": ("The database is right, but people keep seeing the old value.", "Clear the copy after the commit, and give it an expiry time."),
    "copy cleared before the change is visible": ("A reader can put the old value back in the cache just before the change lands.", "Clear the copy after the commit."),
    "marked done before it is done": ("If the work fails once, every retry says 'already done' and nobody does the work.", "Save the proof together with the work, or save it as 'started' and let a retry finish it."),
    "locks, but never looks again": ("The second one waits for the lock, then does the same thing again.", "Look at the row again after getting the lock."),
    "a message can arrive twice": ("Queues and webhooks deliver some messages twice. This would act twice.", "Save the message's ID under a unique rule, in the same transaction."),
    "outside call inside a transaction": ("Locks are held while another company's server thinks. If the transaction is undone, the call is not.", "Commit first, then call."),
}


def git(folder, *a, text=True):
    r = subprocess.run(["git", "-C", folder, *a], capture_output=True, text=text)
    if r.returncode: raise RuntimeError((r.stderr if text else r.stderr.decode("utf-8", "replace")).strip())
    return r.stdout.strip() if text else r.stdout


def find_base(folder, asked):
    if asked: return git(folder, "rev-parse", "--verify", asked + "^{commit}")
    for b in ("origin/HEAD", "origin/main", "origin/master", "main", "master"):
        try: base = git(folder, "merge-base", "HEAD", b)
        except RuntimeError: continue
        if base != git(folder, "rev-parse", "HEAD") or git(folder, "status", "--porcelain", "."): return base
    return git(folder, "rev-parse", "--verify", "HEAD~1")


def look(folder, out):
    P = Project(folder, out); P.load(); return P


def kept(folder, new):
    """Proofs that prove.py left in the project, by row: its folder, what the run said, and whether the code is still the same."""
    out, by = {}, {where(f): f for f in new.fn}
    for d in glob.glob(os.path.join(folder, ".data-brain", "03_test", "proofs", "*-*")):
        try: plan, res = json.load(open(os.path.join(d, "plan.json"))), json.load(open(os.path.join(d, "result.json")))
        except (OSError, ValueError): continue
        same = all(f["where"] in by and text_sha(new.root, by[f["where"]]) == f["text"] for f in res["functions"])
        if res["state"] in ("bug", "clean", "answers"): out[plan["about"]["row"]] = dict(folder=os.path.relpath(d, folder), number=os.path.basename(d).split("-")[0], said=res["state"], current=same)
    return out


def touched(folder, base):
    """The lines that this change wrote, file by file. None means the whole file is new."""
    out, path = {}, None
    for l in git(folder, "-c", "core.quotepath=off", "diff", "-U0", "--no-color", "--no-ext-diff", "--relative", base, "--", ".").split("\n"):
        if l.startswith("+++ "): path = l[6:].rstrip("\t") if l[4:6] == "b/" else None
        elif l.startswith("@@") and path:
            m = re.search(r"\+(\d+)(?:,(\d+))?", l); a, n = int(m[1]), int(m[2] or 1); out.setdefault(path, []).append((a, a + max(n, 2) - 1 if n == 0 else a + n - 1))
    for n in git(folder, "ls-files", "-o", "--exclude-standard").splitlines(): out[n] = None
    return out


def changed_functions(P, lines):
    out = set()
    for f in P.fn:
        if f["path"] not in lines or f["name"].startswith("<"): continue
        L = lines[f["path"]]
        if L is None or any(a <= f["end"] and b >= f["line"] for a, b in L): out.add(f["id"])
    return out


def own(P, g):
    """The functions whose careless step this row is about. The other side of a pair is not the author's doing."""
    return set(route(g["a"])) if g["kind"] == "pair" else {g["at"][3]["id"]}


FACT = {"F1": "Distance costs time", "F2": "One machine is finite", "F3": "Parts fail, and silence can mean anything", "F4": "There is no shared now: copies are always a little old", "F5": "Things overlap", "F6": "Everything changes", "F7": "Data stands for people"}
ALERT = {"several writes, no transaction": 4, "a message can arrive twice": 4, "a copy nobody refreshes": 4, "copy cleared before the change is visible": 4}      # these say one clear thing, so they speak earlier
loud = lambda g: g["score"] >= ALERT.get(g["kind"], 5)
fact = lambda g: FACT["F5" if g["kind"] == "pair" else g["fact"]]


def compare(old, new, lines, back=None):
    """The rows that this change adds, and the ones it closes. A row that only moved is neither."""
    def table(P):
        t = collections.defaultdict(list)
        for g in P.gaps.values(): t[oneline(g).split(" against ")[0]].append(g)
        return t
    A, B = table(old), table(new); best = lambda L: max((g["score"] for g in L), default=0)
    more = [max(L, key=lambda g: g["score"]) for k, L in B.items() if (len(L) > len(A.get(k, [])) or (any(map(loud, L)) and not any(map(loud, A.get(k, []))))) and best(L) > best(A.get(k, []))]
    less = [max(L, key=lambda g: g["score"]) for k, L in A.items() if any(map(loud, L)) and not any(map(loud, B.get(k, [])))]
    gone = collections.Counter((g["kind"], g.get("thing")) for k, L in A.items() if k not in B for g in [max(L, key=lambda g: g["score"])] if loud(g)); mine = changed_functions(new, lines); keep = []
    for g in sorted(more, key=lambda g: -g["score"]):
        if not own(new, g) & mine: continue
        k = (g["kind"], g.get("thing"))
        if gone[k] and oneline(g).split(" against ")[0] not in A: gone[k] -= 1; continue                       # the same step under a new name
        keep.append(g)
    was = {f["path"] for f in old.fn}; hit = set(lines)
    return keep, sorted((g for g in less if {old.fn[i]["path"] for i in own(old, g)} & hit), key=lambda g: -g["score"])


GUARD = {"lock": "takes a lock", "mutex": "takes a lock in memory", "condition": "checks inside the update", "relative": "adds or subtracts in the database", "once": "refuses a repeat"}


SAVES = re.compile(r"^(save|update|upsert|insert|create|delete|remove|destroy|increment|decrement|adjust|persist|bulk|put|write|soft_?delete|get_or_create)", re.I)
KEEPER = re.compile(r"(service|store|repo|repository|dao|mapper|model|manager|session|collection|table|objects|db|tx|trx|dbctx|engine|queries|client|storage|cache)_?$", re.I)


def looks_like_saving(f):
    """A call that reads like a save, although the tool cannot tell which table it reaches."""
    for recv, name, args, line in f["calls"]:
        last = re.sub(r"\(.*|\W+$", "", re.split(r"\?\.|\.|->|::", recv.strip())[-1]) if recv else ""
        if SAVES.match(name) and (KEEPER.search(last) or re.match(r"(save|update|destroy|delete)!|(save|save_and_\w+|bulk_create|\w+!)$", name)): return f"{last}.{name}"
    return None


def namesakes(P, j):
    """Forty classes may be called CreateService. Follow a call only to the one that lives nearest."""
    by = collections.defaultdict(list); here = P.fn[j]["path"].split("/")
    for k in P.fn[j]["down"]: by[label(P.fn[k])].append(k)
    for L in by.values():
        if len(L) == 1: yield L[0]; continue
        near = {k: len(os.path.commonprefix([here[:-1], P.fn[k]["path"].split("/")[:-1]])) for k in L}; top = [k for k in L if near[k] == max(near.values())]
        if len(top) == 1: yield top[0]


def brief(P, lines, top):
    """Changed functions that save data, with what a reader must know to judge them."""
    out, mine = [], changed_functions(P, lines)
    for i in mine:
        f = P.fn[i]
        if re.search(r"migrat", f["path"]): continue
        seen, todo = {i: 0}, [i]
        while todo:
            j = todo.pop(0)
            if seen[j] < 3:
                for k in namesakes(P, j):
                    if k not in seen: seen[k] = seen[j] + 1; todo.append(k)
        W, R = collections.OrderedDict(), set()
        for j in sorted(seen, key=seen.get):
            for v, t, _, fl, how in P.fn[j]["w"]: W.setdefault(t, []).append((seen[j], v, set(fl), P.fn[j]))
            R |= {t for t, *_ in P.fn[j]["r"]}
        if not W:
            c = looks_like_saving(f)
            if c: ups = f["flags"]; out.append(dict(rank=(1, 0), function=label(f), where=at(f), saves=[f"something, through {c} (I cannot tell which table)"], guards=[n for k, n in (("lock", "a lock"), ("mutex", "a lock in memory"), ("tx", "a transaction")) if k in ups], others=[], ask=["What did it read before this save, and can somebody else change that in between?", "If this runs twice at once, or stops halfway and runs again, what is saved?"]))
            continue
        flags = set().union(*(P.fn[j]["flags"] for j in seen)); ups = {u for u in f["up"]} | {w for u in f["up"] for w in P.fn[u]["up"]}; over = set().union(*(P.fn[u]["flags"] for u in ups)) if ups else set()
        things = list(W)[:4]; near = min(w[0] for t in things for w in W[t]); others = []
        for t in things[:2]:
            for a in sorted(P.W.get(t, []), key=lambda a: -len(a["flags"])):
                if a["f"]["id"] not in seen and label(a["f"]) not in [o[1] for o in others]: others.append((t, label(a["f"]), at(a["f"]), sorted(GUARD[x] for x in a["flags"] & set(GUARD))))
        lock = bool(flags & {"lock", "mutex"}); q = []
        both = [t for t in things if t in R]
        if lock: q.append("Is everything it decides on read again AFTER it has the lock? Values handed in by the caller are old.")
        elif both: q.append(f"It reads {both[0]} and later saves it. What if somebody else saves it in between?")
        elif not any(x[2] for t in things for x in W[t]): q.append(f"It saves {things[0]}. Was that decided from something read earlier, perhaps by a caller?")
        if any(re.match("insert|create|add|save|bulk", x[1]) for t in things for x in W[t]): q.append("If this runs twice at once, does a unique rule in the database stop a second row? What does the loser see?")
        if len(W) > 1 and not (flags | over) & {"tx"}: q.append(f"It saves {' and '.join(list(W)[:3])}. I see no transaction. What is left if it stops between them?")
        for k in sorted(k for k, T in P.made_from.items() if set(things) & T)[:1]: q.append(f"The copy {k.split(':', 1)[-1]} is made from {', '.join(sorted(set(things) & P.made_from[k]))}. Is it cleared after the save is final, on every path?")
        fx = [z[1] for j in seen for z in P.fn[j]["fx"]]
        if fx: q.append(f"It also reaches outside ({fx[0][-50:]}). If that part fails or is repeated, is the saved data still true?")
        free = [o for o in others if o[3]]
        if free and not lock: q.insert(0, f"{free[0][1]} saves {free[0][0]} too and {free[0][3][0]}. This one does not. Why?")
        out.append(dict(rank=(near, -len(things)), function=label(f), where=at(f), saves=list(W)[:6], guards=[n for k, n in (("lock", "a lock"), ("mutex", "a lock in memory"), ("tx", "a transaction")) if k in flags] + (["a transaction or lock in a caller"] if over & {"tx", "lock"} and not flags & {"tx", "lock"} else []), others=[dict(saves=o[0], function=o[1], where=o[2], care=o[3]) for o in others[:3]], ask=q[:5]))
    out.sort(key=lambda b: (b["rank"], b["where"])); [b.pop("rank") for b in out]; return out[:top], len(out)


def spot(g):
    if g["kind"] != "pair": return [f"{g['at'][3]['path']}:{g['at'][2]}  {label(g['at'][3])}"]
    L = [f"{at(g['a']['f'])}  {label(g['a']['f'])}"]
    return L + ([f"{at(g['b']['f'])}  {label(g['b']['f'])}"] if g["b"] is not g["a"] else ["the same code, twice at once"])


def mode(g): return "pause,kill" if g["kind"] == "pair" else g["mode"]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("project", nargs="?", default=".")
    p.add_argument("--base"); p.add_argument("--all", action="store_true"); p.add_argument("--top", type=int, default=3); p.add_argument("--brief", type=int, default=5); p.add_argument("--json", action="store_true"); o = p.parse_args(); folder = os.path.abspath(o.project)
    if not survey.languages(): print("No parsers found. Run: pip install -r requirements.txt", file=sys.stderr); sys.exit(2)
    try:
        base = find_base(folder, o.base); names = set(git(folder, "diff", "--name-only", "--relative", base, "--", ".").splitlines()) | set(git(folder, "ls-files", "-o", "--exclude-standard").splitlines())
        code = {n for n in names if os.path.splitext(n)[1].lower() in survey.EXT or n.endswith((".sql", ".xml", ".prisma"))}
        if not code:
            print(json.dumps(dict(base=base, added=[], proven_safe=[], closed=[], read=[])) if o.json else "No source code has changed."); sys.exit(0)
        store = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "data-systems-architect", hashlib.sha1(folder.encode()).hexdigest()[:12]); os.makedirs(store, exist_ok=True)
        with tempfile.TemporaryDirectory() as d:
            tarfile.open(fileobj=io.BytesIO(git(folder, "archive", base, ".", text=False))).extractall(d, filter="data")
            new = look(folder, store); old_store = tempfile.mkdtemp(dir=d, prefix=".store"); shutil.copy(os.path.join(store, "cache.json"), old_store); old = look(d, old_store)
    except (RuntimeError, OSError, tarfile.TarError) as e: print(f"Could not compare: {e}", file=sys.stderr); sys.exit(2)
    lines = touched(folder, base); added, closed = compare(old, new, lines); reads, total = brief(new, lines, o.brief); weak = [g for g in added if not loud(g)]; added = added if o.all else [g for g in added if loud(g)]
    K = kept(folder, new); proof = lambda g: K.get(oneline(g).split(" against ")[0]); safe = [g for g in added if proof(g) and proof(g)["said"] == "clean" and proof(g)["current"]]; added = [g for g in added if g not in safe]
    if o.json: print(json.dumps(dict(base=base, files=len(code), added=[dict(score=g["score"], gap=oneline(g), why=why(g), fact=fact(g), where=spot(g), seen=STORY.get(g["kind"], ("", ""))[0], cure=STORY.get(g["kind"], ("", ""))[1], mode=mode(g), proof=proof(g)) for g in added], proven_safe=[dict(gap=oneline(g), proof=proof(g)) for g in safe], closed=[oneline(g) for g in closed], read=reads), indent=1)); sys.exit(bool(added))
    print(f"{len(code)} changed files, compared with {base[:9]}.")
    if not added: print("No alert." + (f" ({len(weak)} weaker: --all)" if weak else ""))
    for n, g in enumerate(added[:o.top], 1):
        s = STORY.get(g["kind"], (why(g), "")); L = spot(g)
        print(f"\n{n}. {oneline(g)}\n   What could happen  {s[0]}\n   Where              {L[0]}" + "".join(f"\n                      {x}" for x in L[1:]) + f"\n   Why I ask          {why(g)}\n   The fact behind it {fact(g)}\n   Usual cure         {s[1]}\n   " + (f"Proven             it goes wrong when run. Watch {proof(g)['folder']}/replay.html" if proof(g) and proof(g)["current"] and proof(g)["said"] == "bug" else f"Run already        the saved data stayed right, but the callers got other answers: {proof(g)['folder']}/RESULT.md" if proof(g) and proof(g)["current"] else f"Old proof          proof {proof(g)['number']} said {proof(g)['said']}, but this code has changed since. Run: prove.py rerun {o.project} {proof(g)['number']}" if proof(g) else f"Prove it           prove.py new {o.project} {(g['a']['f'] if g['kind'] == 'pair' else g['at'][3])['path']}:{(g['a']['f'] if g['kind'] == 'pair' else g['at'][3])['line']}"))
    if len(added) > o.top: print(f"\n{len(added) - o.top} more: --top {len(added)}")
    if safe: print("\nProven safe by a run, and unchanged since: " + "; ".join(f"{oneline(g)} (proof {proof(g)['number']})" for g in safe))
    if closed: print("\nThis change closes: " + "; ".join(oneline(g) for g in closed[:5]) + (f" and {len(closed) - 5} more" if len(closed) > 5 else ""))
    if reads:
        print(f"\nChanged code that saves data: {total}. An alert only knows simple shapes, so read these{' first' if total > len(reads) else ''}:")
        for r in reads:
            print(f"\n- {r['function']}  {r['where']}\n    saves      {', '.join(r['saves'])}\n    protected  {', '.join(r['guards']) or 'nothing that I can see'}")
            for x in r["others"]: print(f"    also saves {x['saves']}: {x['function']}  {x['where']}" + (f"  ({', '.join(x['care'])})" if x["care"] else ""))
            for x in r["ask"]: print(f"    ask        {x}")
    if added or reads: print("\nThese are questions, not verdicts. Run the test before you believe them.")
    sys.exit(bool(added))


if __name__ == "__main__": main()
