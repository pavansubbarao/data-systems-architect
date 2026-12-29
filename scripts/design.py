#!/usr/bin/env python3
"""The design behind the code, recovered from the code. survey.py uses this file; it has no commands of its own.

It adds four things to the map: how modules depend on each other, the journey of each request, message and
timer from its first line to the last change, the states that rows move through, and a reading ledger that
counts which functions somebody has really read. It also lays out the workspace: five numbered stages,
each with a contract, and generated pages kept apart from written ones.
"""
import collections, hashlib, os, re, subprocess, sys
import survey as S
PRIVATE = re.compile(r"status|state|phase|stage", re.I)

STAGES = {
"01_read": ("read the code that matters", "Know what the code promises, function by function, instead of guessing from names.", ["`survey.py read PROJECT`: it prints the next unread code, about 6,000 tokens at a time", "../_map/DESIGN.md, once, to know where you are"], "the rest of `_map/`, or whole source files", ["Read what is printed. For each function write one line: what it promises, what it relies on, what it does when something fails.", "Record it: `survey.py note PROJECT R7 \"...\"`. A line that only repeats the name is not a note.", "Go on until level A is 100%. Then level B. Level C is sampled: read ten, and more if one of them surprises you.", "A changed function becomes unread again by itself."], "reading.tsv, written by the script", "Pick three notes at random and open the code beside them. Are they true?"),
"02_rules": ("name what must never be wrong", "A collision is only a fault if it breaks a rule. Find the rules.", ["../01_read/reading.tsv", "../_map/states.md", "../_map/stores/<thing>.md, for the things that matter"], "source files, except at a line a page names", ["For each important thing, write one rule that a query could check.", "Say where it is decided, as `path:line`. If the answer is \"nowhere\" or \"in three places\", write that: it is a finding.", "List every writer that could break it, also clean-up, retries and support tools."], "rules.md", "The person who owns the product reads the rules aloud and corrects them. Nothing below is worth doing before that."),
"03_test": ("run the collisions", "Turn suspicions into results.", ["../02_rules/rules.md", "`survey.py next PROJECT`: the strongest untested rows, with their lines", "`survey.py show PROJECT G12`: one row"], "the whole of ledger.tsv", ["Take rows that can break a rule first, whatever their score.", "Before each run, bet: `survey.py bet PROJECT G12 70`. A guess you wrote down cannot be bent afterwards.", "`prove.py new PROJECT G12` writes the test for the row. Fill its blanks, then `prove.py run`. It marks the row. If only the statements can be run, say so.", "By hand: `survey.py mark PROJECT G12 clean|bug|dead|blocked \"what was run\"`", "After a bug: `survey.py like PROJECT G12`. A fault seldom lives alone."], "ledger.tsv, written by the script; replay pages in replays/", "Watch one replay. Could it happen on a Tuesday afternoon, and who would be hurt?"),
"04_report": ("say what is true", "Tell people what was found, what was not tested and what cannot be seen.", ["ledger rows marked bug", "../02_rules/rules.md", "../_map/COVERAGE.md"], "clean rows, one by one: give their number", ["Copy the finding format from the skill's find.md. Every claim ends with `path:line`.", "Three lists: proven, not tested, not visible. Never the words \"the project is safe\"."], "report.md", "Read it as the person who has to fix it on Monday. Is the first step clear?"),
}
RULES = """---
provenance: anchored
---
# What must never be wrong

Copy the block. One rule each, about ten for a whole project. `survey.py check` fails when a `path:line` no longer exists.

<!--
## A closed group stays closed
- Query that finds a violation: `select ...`
- Decided at: path/to/file.py:120, or "nowhere"
- Can be broken by: GroupService.close, RepairJob.run
- If broken: who is hurt, and how soon someone notices
-->
"""

def sha(P): return subprocess.run(["git", "-C", P.root, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "no-git"
def front(P): return f"---\nprovenance: generated\nbuilt_from: {sha(P)}\n---\n"
def once(P, name, text):
    if not os.path.exists(os.path.join(P.out, name)): S.page(P, name, text)

def build(P):
    S.page(P, "CLAUDE.md", """# Data brain
What this project stores, who changes it, what must never be wrong, and what has been proven.

| Folder | Holds |
|---|---|
| `_map/` | generated pages. Never edit; run `survey.py map PROJECT` again |
| `01_read/` | which code has been read, and what it promises |
| `02_rules/` | what must never be wrong, written by people |
| `03_test/` | the ledger of collisions and their results |
| `04_report/` | what leaves this folder |

| If | Go to | Then stop at |
|---|---|---|
| you are new here | `_map/DESIGN.md`, then `_map/COVERAGE.md` | nothing to approve |
| you start or continue the work | run `survey.py status PROJECT`; open the CONTEXT.md of the first stage that is not done | its human check |
| you change one table, key or queue | `_map/stores/<name>.md` | nothing to approve |
| you ask how one request works | `survey.py show PROJECT <function>` | nothing to approve |

Never load all of `_map/`, or a stage that is not yours. "Not tested" is never "safe".

**The one rule:** nothing moves to the next stage until a person has read the output of the last one.
""")
    S.page(P, "CONTEXT.md", "# The work on one screen\n\n`_map` is built by script. Then:\n\n| Stage | Job | Leaves |\n|---|---|---|\n" + "".join(f"| [{k}]({k}/CONTEXT.md) | {v[0]} | {v[5]} |\n" for k, v in STAGES.items()) + "\nState lives in files: `survey.py status PROJECT` reads it, nobody has to remember it.\n")
    for k, (job, why, inp, no, how, out, human) in STAGES.items():
        S.page(P, f"{k}/CONTEXT.md", f"# {k}: {job}\n\nOne job: {why}\nBudget: about 8k tokens at a time.\n\n## Inputs\n" + "\n".join("- " + x for x in inp) + f"\n\nDo NOT load: {no}.\n\n## Process\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(how, 1)) + f"\n\n## Outputs\n- {out}\n\n## Human check\n{human}\n")
    once(P, "02_rules/rules.md", RULES)
    overview(P); states(P); journeys(P); units(P)

# ---- how the modules hang together
def overview(P):
    E = collections.Counter(); use = collections.defaultdict(set); by = collections.defaultdict(set)
    for f in P.fn:
        for i in f["direct"]:
            g = P.fn[i]
            if g["mod"] != f["mod"]: E[f["mod"], g["mod"]] += 1; use[f["mod"]].add(g["mod"]); by[g["mod"]].add(f["mod"])
    mods = sorted(set(P.mod.values())); comp = circles(mods, use); ring = [c for c in comp if len(c) > 1]; level = {}
    where = {m: i for i, c in enumerate(comp) for m in c}
    for i, c in enumerate(comp): level[i] = 1 + max([level[where[n]] for m in c for n in use[m] if where[n] != i] or [0])       # comp comes lowest first
    L = collections.defaultdict(list); [L[level[where[m]]].append(m) for m in mods if use[m] or by[m]]
    own = collections.defaultdict(collections.Counter)
    for t, A in P.W.items():
        for a in {x["f"]["id"]: x for x in A}.values(): own[t][a["f"]["mod"]] += 1
    kinds = collections.Counter(S.kind(s) for s, _ in P.start); shared = sorted((t for t in own if len(own[t]) > 1), key=lambda t: -len(own[t])); alone = [m for m in mods if not use[m] and not by[m]]
    out = [(f, what) for f in P.fn for k, what, _ in f["fx"] if k == "outside call"]; msg = [(f, what) for f in P.fn for k, what, _ in f["fx"] if k == "message"]; copies = getattr(P, "made_from", {})
    S.page(P, "_map/DESIGN.md", front(P) + f"# The design, as the code has it\n\n{len(mods)} modules, {len(P.fn)} functions. Work that changes data starts at " + ", ".join(f"{n} {k}{'s' if n != 1 else ''}" for k, n in kinds.most_common()) + ".\n\n## Layers\nEach line uses only what stands above it.\n" + ("\n".join(f"{i}. {', '.join(L[i][:14])}{f' and {len(L[i]) - 14} more' if len(L[i]) > 14 else ''}" for i in sorted(L)) or "One layer: no calls between modules were seen.") +
        "\n\n## Circles\n" + ("\n".join(f"- {', '.join(c[:10])}{' ...' if len(c) > 10 else ''}: change these together" for c in ring) or "none") +
        "\n\n## Most used modules\n" + "\n".join(f"- {m}: used by {len(by[m])} modules" for m in sorted(by, key=lambda m: -len(by[m]))[:12]) + (f"\n\n{len(alone)} modules neither call nor are called, as far as the calls could be followed." if alone else "") +
        "\n\n## Who owns what\nA thing written from several modules has no owner, and its rules live nowhere.\n" + ("\n".join(f"- [{t}](stores/{S.slug(t)}.md): {', '.join(f'{m} ({n})' for m, n in own[t].most_common(5))}" for t in shared[:30]) or "Every stored thing is written from one module.") +
        "\n\n## Copies\nA cache is a second home for a fact. Each one needs an answer to: who refreshes it?\n" + ("\n".join(f"- `{k}` is made from {', '.join(sorted(v)[:6])}" for k, v in sorted(copies.items())[:40]) or "none seen") +
        "\n\n## Messages sent\n" + ("\n".join(S.cut(sorted({f"- `{w}` in {S.label(f)} {S.at(f)}" for f, w in msg}), 25, "survey.py show")) or "none seen") + "\n\n## Calls to the outside\n" + ("\n".join(S.cut(sorted({f"- `{w}` in {S.label(f)} {S.at(f)}" for f, w in out}), 25, "survey.py show")) or "none seen"))
    P.level = level
def circles(nodes, use):
    """Groups of modules that can reach each other, lowest first (Tarjan, without recursion)."""
    n, low, idx, on, st, out = 0, {}, {}, set(), [], []
    for r in nodes:
        if r in idx: continue
        todo = [(r, iter(sorted(use[r])))]; idx[r] = low[r] = n; n += 1; st.append(r); on.add(r)
        while todo:
            v, it = todo[-1]; w = next(it, None)
            if w is None:
                todo.pop()
                if todo: low[todo[-1][0]] = min(low[todo[-1][0]], low[v])
                if low[v] == idx[v]:
                    c = []
                    while True:
                        x = st.pop(); on.discard(x); c.append(x)
                        if x == v: break
                    out.append(sorted(c))
            elif w not in idx: idx[w] = low[w] = n; n += 1; st.append(w); on.add(w); todo.append((w, iter(sorted(use[w]))))
            elif w in on: low[v] = min(low[v], idx[w])
    return out

# ---- how rows change state
def states(P):
    M = collections.defaultdict(lambda: collections.defaultdict(list))
    for f in P.fn:
        for l, q, w, _ in f["stm"]:
            for v, t in w:
                if v != "update" or " set " not in q: continue
                s, _, c = q.split(" set ", 1)[1].partition(" where ")
                for m in re.finditer(r"\b(\w*(?:status|state|phase|stage))=('[^']*'|[^,\s()]+)", s, re.I):
                    a = re.search(rf"\b{re.escape(m[1])}\s*(=|!=|<>|in|not in)\s*\(?((?:'[^']*'|[^\s,()]+)(?:,'[^']*')*)", c); M[t][m[1]].append((m[2], (a[1] + " " + a[2]) if a else "", f, l))
        for t, attr, val, _, l in f["moves"]:
            if PRIVATE.search(attr): M[t][attr].append((val, "", f, l))
    L = []
    for t in sorted(M):
        for a in sorted(M[t]):
            R = sorted({(v, c, S.label(f), f"{f['path']}:{l or f['line']}") for v, c, f, l in M[t][a]}); free = sum(not c for _, c, *_ in R)
            L += [f"\n## {t}.{a}", f"{len(R)} places set it, {free} of them without looking at the old value in the same statement.", "| Becomes | Only if it was | Set by | Where |", "|---|---|---|---|"] + ["| " + " | ".join(x.replace("|", "/") or "**anything**" for x in r) + " |" for r in R[:40]]
    S.page(P, "_map/states.md", front(P) + "# States and who moves them\n\nA row in a state column is a small machine. Draw it from this table, then ask: which arrow should not exist? **anything** means that the write can leave any state, unless the code around it holds a lock.\n" + ("\n".join(L) or "\nNo state columns seen."))

# ---- one request from start to end
def journey(P, s, limit=70):
    L = [f"# {S.kind(s)}: {S.label(s)}" + (f" ({s['entry'][1]})" if s["entry"] else ""), f"Starts at {S.at(s)}. Steps in the order of the code; loops and branches are not shown.", ""]; full = [0]
    say = dict(read="reads   ", write="WRITES  ", send="SENDS   ", outside="CALLS OUT", lock="LOCKS   ")
    memo = {}
    def matters(i):
        if i in memo: return memo[i]
        memo[i] = False; f = P.fn[i]; memo[i] = bool(f["w"] or f["r"] or f["fx"]) or any(matters(j) for j in f["down"]); return memo[i]
    def walk(f, d, path):
        if f["flags"] & {"tx"} and d < 9: L.append("  " * d + "[transaction somewhere in this function]")
        seen = set()
        for e in sorted(f["ev"], key=lambda e: e[0]):
            if len(L) > limit: full[0] = 1; return
            if e[1] == "call":
                for i in e[2][:3]:
                    if i in path or not matters(i): continue
                    g = P.fn[i]; L.append("  " * d + f"-> {S.label(g)} {S.at(g)}" + (f"   (one of {len(e[2])} that fit)" if len(e[2]) > 1 else ""))
                    if d < 9: walk(g, d + 1, path | {i})
            elif (e[1], e[2]) not in seen: seen.add((e[1], e[2])); L.append("  " * d + f"{say[e[1]]} {str(e[2])[:170]}" + (f"   line {e[0]}" if e[0] else ""))
    old = sys.getrecursionlimit(); sys.setrecursionlimit(max(old, 20000))
    try: walk(s, 0, {s["id"]})
    finally: sys.setrecursionlimit(old)
    return L + (["... longer than this page. Show a function further down."] if full[0] else [])
def journeys(P, most=300):
    A = sorted(P.start, key=lambda t: (t[0]["entry"] is None, -len({w[1] for i in t[1] for w in P.fn[i]["w"]}), S.where(t[0])))[:most]; names = collections.Counter()
    L = []
    for s, seen in A:
        n = S.slug(S.label(s)); names[n] += 1; n += f"-{names[n]}" if names[n] > 1 else ""; S.page(P, f"_map/journeys/{n}.md", front(P) + "\n".join(journey(P, s))); L.append(f"- [{S.label(s)}]({n}.md) {S.kind(s)}: {(s['entry'] or ['', s['path']])[1]}")
    S.page(P, "_map/journeys/INDEX.md", front(P) + f"# Journeys\n\n{len(A)} of {len(P.start)} places where changing work starts. The others: `survey.py show PROJECT <function>`.\n\n" + "\n".join(L))

# ---- what has been read
READ = os.path.join("01_read", "reading.tsv")
def units(P):
    """Every function, in three levels. A touches data. B leads there. C is the rest."""
    useful = {i for _, seen in P.start for i in seen}; src = {}; P.units = []; old = {}; p = os.path.join(P.out, READ)
    if os.path.exists(p):
        for l in open(p, encoding="utf-8").read().split("\n")[1:]:
            c = l.split("\t")
            if len(c) >= 6: old[c[1]] = c
    top = max([int(c[0][1:]) for c in old.values()] or [0]); seen = collections.Counter(); hot = collections.Counter(a["f"]["id"] for A in P.W.values() for a in A)
    up = {i for i, f in enumerate(P.fn) if f["w"] or f["r"] or f["fx"] or f.get("cache") or f["flags"] & {"mutex", "lock"}}; lead, todo = set(up), list(up)
    while todo:
        for u in P.fn[todo.pop()]["up"]:
            if u not in lead: lead.add(u); todo.append(u)
    for f in P.fn:
        if f["name"] == "(top level)" and not f["w"] or f["empty"] and not f["w"]: continue
        if f["path"] not in src: src[f["path"]] = open(os.path.join(P.root, f["path"]), encoding="utf-8", errors="replace").read().split("\n")
        body = "\n".join(src[f["path"]][f["line"] - 1:f["end"]]); k = re.sub(r"\s+", " ", S.where(f)); seen[k] += 1; k += f"#{seen[k]}" if seen[k] > 1 else ""; h = hashlib.sha1(body.encode()).hexdigest()[:10]; o = old.get(k)
        lv = "A" if f["id"] in up else "B" if f["id"] in lead or f["id"] in useful else "C"
        P.units.append(dict(f=f, key=k, sha=h, level=lv, body=body, id=o[0] if o else None, note=o[5] if o and o[3] == h else "", stale=bool(o and o[3] != h and o[5])))
    P.units.sort(key=lambda u: (u["level"], not u["f"]["w"], -hot[u["f"]["id"]], u["key"]))
    for u in P.units:
        if not u["id"] and u["level"] != "C": top += 1; u["id"] = f"R{top}"
    for u in P.units:
        if not u["id"]: top += 1; u["id"] = f"R{top}"
    save(P)
def save(P):
    os.makedirs(os.path.join(P.out, "01_read"), exist_ok=True)
    with open(os.path.join(P.out, READ), "w", encoding="utf-8") as o: o.write("id\tfunction\tlevel\tsha\tline\tnote\n" + "".join("\t".join([u["id"], u["key"], u["level"], u["sha"], str(u["f"]["line"]), u["note"]]) + "\n" for u in P.units))
def progress(P):
    n, d = collections.Counter(u["level"] for u in P.units), collections.Counter(u["level"] for u in P.units if u["note"]); say = dict(A="touch data", B="lead there", C="the rest"); st = sum(u["stale"] and not u["note"] for u in P.units)
    r = open(os.path.join(P.out, "02_rules", "rules.md"), encoding="utf-8").read(); rules = len(re.findall(r"^## ", re.sub(r"<!--.*?-->", "", r, flags=re.S), re.M))
    return "Read: " + ", ".join(f"{d[k]} of {n[k]} that {say[k]}" if k != "C" else f"{d[k]} of {n[k]} others" for k in "ABC") + f"{f' ({st} changed since they were read)' if st else ''}.\nRules written: {rules}. Report: {'yes' if os.path.exists(os.path.join(P.out, '04_report', 'report.md')) else 'not yet'}." + (lambda c: f"\nProofs: {', '.join(f'{v} {k}' for k, v in c.most_common())}." if c else "")(collections.Counter(s for _, s, _ in proof_states(P))) + score(P)
def do_read(P, o):
    Q = [u for u in P.units if not u["note"] and (not o.module or u["f"]["mod"] == o.module)]; room = o.budget * 4; shown = 0
    print(progress(P) + "\n")
    for u in Q:
        size = len(u["body"]) + 120
        if shown and size > room: break
        f = u["f"]; room -= size; shown += 1; b = u["body"].split("\n")
        print(f"## {u['id']} [{u['level']}] {S.label(f)}  {S.at(f)}" + ("  CHANGED since it was read" if u["stale"] else "") + ("\n   writes " + ", ".join(sorted({w[1] for w in f["w"]})) if f["w"] else "") + "\n" + "\n".join(f"{f['line'] + i:>5}  {l}" for i, l in enumerate(b[:400])) + (f"\n       ... {len(b) - 400} more lines: read the file from line {f['line'] + 400}" if len(b) > 400 else "") + "\n")
        if room <= 0: break
    if not Q: print("Everything here has been read." if P.units else "No functions found."); return 0
    print(f"{shown} shown, {len(Q) - shown} left. For each: survey.py note PROJECT {Q[0]['id']} \"what it promises, relies on, and does when something fails\""); return 0
def do_note(P, o):
    if len(o.rest) < 2: print("Use: note PROJECT R7 \"...\"", file=sys.stderr); return 2
    u = next((u for u in P.units if u["id"] == o.rest[0]), None); t = re.sub(r"\s+", " ", " ".join(o.rest[1:])).strip()
    if not u: print(f"No function {o.rest[0]}", file=sys.stderr); return 2
    if len(t.split()) < 5: print("Too short to help the next reader. Say what it promises, what it relies on, or what it does when something fails.", file=sys.stderr); return 2
    u["note"] = t; save(P); print(progress(P).split("\n")[0]); return 0

# ---- bets, and relatives
def bets(P):
    p = os.path.join(P.out, "03_test", "bets.tsv"); return dict(l.split("\t")[:2] for l in open(p, encoding="utf-8").read().split("\n")[1:] if l) if os.path.exists(p) else {}
def do_bet(P, o):
    g = next((g for g in P.gaps.values() if o.rest and g["id"] == o.rest[0]), None)
    if not g or len(o.rest) != 2 or not o.rest[1].rstrip("%").isdigit() or not 1 <= int(o.rest[1].rstrip("%")) <= 99: print("Use: bet PROJECT G12 70. From 1 to 99: nothing is certain before the test", file=sys.stderr); return 2
    if g["status"] != "untested": print(f"{g['id']} is already marked {g['status']}. A bet after the result is worth nothing.", file=sys.stderr); return 2
    B = bets(P)
    if g["id"] in B: print(f"You already said {B[g['id']]}%. The first bet stands.", file=sys.stderr); return 2
    B[g["id"]] = o.rest[1].rstrip("%")
    with open(os.path.join(P.out, "03_test", "bets.tsv"), "w", encoding="utf-8") as f: f.write("id\tsure\n" + "".join(f"{k}\t{v}\n" for k, v in B.items()))
    print(f"{g['id']}: {B[g['id']]}% sure that it is a bug. Now test it."); return 0
def score(P):
    by = {g["id"]: g["status"] for g in P.gaps.values()}; D = [(int(v) / 100, by[k] == "bug") for k, v in bets(P).items() if by.get(k) in ("bug", "clean", "dead")]
    if not D: return ""
    n = len(D); said, was = sum(p for p, _ in D) / n, sum(b for _, b in D) / n; err = sum((p - b) ** 2 for p, b in D) / n
    return f"\nBets settled: {n}. On average you were {100 * said:.0f}% sure, and {100 * was:.0f}% were bugs. Error {err:.2f}, where 0 is perfect and 0.25 is a coin." + (" Too few to judge yourself by." if n < 10 else " You see ghosts: doubt your next hunch." if said - was > .15 else " You are too kind to the code." if was - said > .15 else " Your judgement is well tuned.")
def shape(g):
    """What a fault looks like when names are taken away."""
    if g["kind"] != "pair": return {g["kind"]}
    a, b = g["a"], g["b"]; return {"pair", "looks first" if a["rmw"] else "checks, then adds" if a["check_insert"] else "blind", re.sub(r"\s.*|\d", "", a["verb"]), "the other side is careful" if b["flags"] & {"lock", "condition", "mutex"} else "both careless", "in a transaction" if a["tx"] else "no transaction", "whole row" if any("whole old row" in w for w in g["why"]) else "some columns"}
def do_like(P, o):
    g = next((g for g in P.gaps.values() if o.rest and g["id"] == o.rest[0]), None)
    if not g: print("Use: like PROJECT G12", file=sys.stderr); return 2
    A = shape(g); R = sorted(((len(A & shape(h)) / len(A | shape(h)), h) for h in P.gaps.values() if h is not g and h["status"] == "untested"), key=lambda t: (-t[0], -t[1]["score"], int(t[1]["id"][1:]))); R = [t for t in R if t[0] >= .7]
    print(f"{S.oneline(g)}\nIts shape: {', '.join(sorted(A))}\n\n{len(R)} untested rows look like it" + (":" if R else "."))
    for q, h in R[:max(o.top, 20)]: print(f"  {h['id']:>6} {100 * q:.0f}%  {S.oneline(h)}")
    if R: print("\nAsk why it was easy to get wrong. One helper, constraint or rule that makes this shape impossible beats one fix per row.")
    return 0

# ---- would this key work as a shard key?
def do_shard(P, o):
    if not o.key: print("Give --key customer_id, or several with commas", file=sys.stderr); return 2
    Q = [(f, l, q, sorted({t for _, t in w} | set(r)), bool(w)) for f in P.fn for l, q, w, r in f["stm"]]
    if not Q: print("No SQL statements were seen, so this cannot be judged. ORM calls hide their conditions; use fit.py shard on real traffic.", file=sys.stderr); return 2
    for key in o.key.split(","):
        pat = re.compile(r"(?<![a-z0-9])" + re.escape(S.snake(key)).replace("_", "_?") + r"(?![a-z0-9])", re.I); yes = [q for q in Q if pat.search(q[2])]; no = [q for q in Q if not pat.search(q[2])]; T = {t for q in Q for t in q[3]}; has = {t for q in yes for t in q[3]}
        print(f"{key}: {len(yes)} of {len(Q)} statements name it ({100 * len(yes) // len(Q)}%). {len(no)} would ask every shard, or belong to tables that must be copied to all of them.\n  Tables never seen with it: {', '.join(sorted(T - has)[:25]) or 'none'}")
        for f, l, q, t, w in sorted(no, key=lambda z: (not z[4], z[0]["path"], z[1]))[:o.top * 4]: print(f"  {'WRITE' if w else 'read '} {f['path']}:{l or f['line']}  {q[:130]}")
        torn = [(s, {t for i in seen for _, _, w, _ in P.fn[i]["stm"] for _, t in w}) for s, seen in P.start]; torn = [(s, sorted(t - has), sorted(t & has)) for s, t in torn if t - has and t & has]
        print(f"  {len(torn)} journeys write both to tables with this key and to tables without it: these transactions would be torn apart." + "".join(f"\n    {S.label(s)}: {', '.join(b[:4])} with it, {', '.join(a[:4])} without" for s, a, b in torn[:o.top])); print()
    print("Counted in the code, not in traffic: one statement may be 90% of your load. Ask fit.py shard next."); return 0

# ---- is the workspace sound?
def proof_states(P):
    """Each kept proof and where it stands, read from its folder."""
    import prove
    return [(os.path.basename(d).split("-")[0], *prove.state(S, P, d)) for d in prove.proofs(P)]
def do_check(P, o):
    bad, warn = [], []; words = lambda n: len(open(os.path.join(P.out, n), encoding="utf-8").read().split())
    for n, m in [("CLAUDE.md", 600), ("CONTEXT.md", 350)] + [(f"{k}/CONTEXT.md", 350) for k in STAGES]:
        if not os.path.exists(os.path.join(P.out, n)): bad.append(f"{n} is missing")
        elif words(n) > m: bad.append(f"{n} holds {words(n)} words, more than {m}: it stores what it should point to")
        elif n.count("/") and "## Human check" not in open(os.path.join(P.out, n), encoding="utf-8").read(): bad.append(f"{n} has no human check")
    for n in ("02_rules/rules.md", "04_report/report.md"):
        p = os.path.join(P.out, n)
        if not os.path.exists(p): continue
        t = re.sub(r"<!--.*?-->", "", open(p, encoding="utf-8").read(), flags=re.S)
        for m in re.finditer(r"([\w./@+-]+\.\w{1,5}):(\d+)", t):
            f = os.path.join(P.root, m[1])
            if not os.path.isfile(f): bad.append(f"{n} points at {m[0]}, which does not exist")
            elif int(m[2]) > sum(1 for _ in open(f, "rb")): bad.append(f"{n} points at {m[0]}, past the end of the file")
        for b in re.split(r"^## ", t, flags=re.M)[1:] if n.startswith("02") else []:
            if not re.search(r"Decided at:\s*\S", b): bad.append(f"Rule \"{b.splitlines()[0]}\" does not say where it is decided")
    A = [u for u in P.units if u["level"] == "A"]; d = sum(bool(u["note"]) for u in A)
    if d < len(A): warn.append(f"stage 01 is not done: {len(A) - d} functions that touch data are unread")
    if not re.search(r"^## ", re.sub(r"<!--.*?-->", "", open(os.path.join(P.out, "02_rules", "rules.md"), encoding="utf-8").read(), flags=re.S), re.M): warn.append("stage 02 is not done: no rules yet")
    for n, s, why_ in proof_states(P):
        if s in ("old", "bug", "to fill", "not tested"): warn.append(f"proof {n} is {s}: {why_}")
    left = [g for g in P.gaps.values() if g["score"] >= 5 and g["status"] == "untested"]
    if left: warn.append(f"stage 03 is not done: {len(left)} strong rows are untested")
    print("\n".join(["FAIL  " + b for b in bad] + ["open  " + w for w in warn]) or "Sound and complete."); return 1 if bad else 0
if __name__ == "__main__": print(__doc__)
