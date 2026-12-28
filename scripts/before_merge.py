#!/usr/bin/env python3
"""Look at ONE change, before it is merged: does it add a bug that needs bad timing to appear?

    python before_merge.py                      your work against the main branch
    python before_merge.py path/to/project --base HEAD~1

It recovers the project's design twice, before and after the change, and tells you only what is
different: the questions this change adds, and the ones it closes. Old trouble is left alone.
Nothing has to be running. It never changes the project and sends nothing anywhere.

A line here is a question, not a verdict. `wire_test.py` answers it by running the real program.

  --base REF     compare with this commit or branch (default: where you left main or master)
  --all          also the weaker questions (score below 5)
  --top N        show at most N (default 3)
  --json         machine-readable

Exit code 0: nothing new. 1: this change adds a question. 2: could not look.
Needs git, and: pip install -r requirements.txt
"""
import argparse, collections, hashlib, json, os, shutil, subprocess, sys, tarfile, tempfile, io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import survey
from survey import Project, at, label, oneline, route, why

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


def places(P, g):
    if g["kind"] != "pair": return {f["path"] for f in (g["start"], g["at"][3])}
    return {P.fn[i]["path"] for a in (g["a"], g["b"]) for i in route(a)}


def compare(old, new, changed):
    """The rows that this change adds, and the ones it closes. A row that only moved is neither."""
    def table(P):
        t = collections.defaultdict(list)
        for g in P.gaps.values(): t[oneline(g).split(" against ")[0]].append(g)
        return t
    A, B = table(old), table(new); best = lambda L: max((g["score"] for g in L), default=0)
    more = [max(L, key=lambda g: g["score"]) for k, L in B.items() if (len(L) > len(A.get(k, [])) or best(L) >= 5 > best(A.get(k, []))) and best(L) > best(A.get(k, []))]
    less = [max(L, key=lambda g: g["score"]) for k, L in A.items() if best(L) >= 5 and best(B.get(k, [])) < 5]
    return (sorted((g for g in more if places(new, g) & changed), key=lambda g: -g["score"]), sorted((g for g in less if places(old, g) & changed), key=lambda g: -g["score"]))


def spot(g):
    if g["kind"] != "pair": return [f"{g['at'][3]['path']}:{g['at'][2]}  {label(g['at'][3])}"]
    L = [f"{at(g['a']['f'])}  {label(g['a']['f'])}"]
    return L + ([f"{at(g['b']['f'])}  {label(g['b']['f'])}"] if g["b"] is not g["a"] else ["the same code, twice at once"])


def mode(g): return "pause,kill" if g["kind"] == "pair" else g["mode"]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("project", nargs="?", default=".")
    p.add_argument("--base"); p.add_argument("--all", action="store_true"); p.add_argument("--top", type=int, default=3); p.add_argument("--json", action="store_true"); o = p.parse_args(); folder = os.path.abspath(o.project)
    if not survey.languages(): print("No parsers found. Run: pip install -r requirements.txt", file=sys.stderr); sys.exit(2)
    try:
        base = find_base(folder, o.base); names = set(git(folder, "diff", "--name-only", "--relative", base, "--", ".").splitlines()) | set(git(folder, "ls-files", "-o", "--exclude-standard").splitlines())
        code = {n for n in names if os.path.splitext(n)[1].lower() in survey.EXT or n.endswith((".sql", ".xml", ".prisma"))}
        if not code:
            print(json.dumps(dict(base=base, added=[], closed=[])) if o.json else "No source code has changed."); sys.exit(0)
        store = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "data-systems-architect", hashlib.sha1(folder.encode()).hexdigest()[:12]); os.makedirs(store, exist_ok=True)
        with tempfile.TemporaryDirectory() as d:
            tarfile.open(fileobj=io.BytesIO(git(folder, "archive", base, ".", text=False))).extractall(d, filter="data")
            new = look(folder, store); old_store = tempfile.mkdtemp(dir=d, prefix=".store"); shutil.copy(os.path.join(store, "cache.json"), old_store); old = look(d, old_store)
    except (RuntimeError, OSError, tarfile.TarError) as e: print(f"Could not compare: {e}", file=sys.stderr); sys.exit(2)
    added, closed = compare(old, new, code); weak = [g for g in added if g["score"] < 5]; added = added if o.all else [g for g in added if g["score"] >= 5]
    if o.json: print(json.dumps(dict(base=base, files=len(code), added=[dict(score=g["score"], gap=oneline(g), why=why(g), where=spot(g), seen=STORY.get(g["kind"], ("", ""))[0], cure=STORY.get(g["kind"], ("", ""))[1], mode=mode(g)) for g in added], closed=[oneline(g) for g in closed]), indent=1)); sys.exit(bool(added))
    print(f"{len(code)} changed files, compared with {base[:9]}.")
    if not added: print("This change adds no strong question about timing or crashes." + (f" ({len(weak)} weaker: --all)" if weak else ""))
    for n, g in enumerate(added[:o.top], 1):
        s = STORY.get(g["kind"], (why(g), "")); L = spot(g)
        print(f"\n{n}. {oneline(g)}\n   What could happen  {s[0]}\n   Where              {L[0]}" + "".join(f"\n                      {x}" for x in L[1:]) + f"\n   Why I ask          {why(g)}\n   Usual cure         {s[1]}\n   Prove it           wire_test.py --mode {mode(g)}")
    if len(added) > o.top: print(f"\n{len(added) - o.top} more: --top {len(added)}")
    if closed: print("\nThis change closes: " + "; ".join(oneline(g) for g in closed[:5]) + (f" and {len(closed) - 5} more" if len(closed) > 5 else ""))
    if added: print("\nThese are questions, not verdicts. Run the test before you believe them.")
    sys.exit(bool(added))


if __name__ == "__main__": main()
