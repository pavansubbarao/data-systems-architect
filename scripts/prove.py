#!/usr/bin/env python3
"""Turn one question into a run that proves it, or clears it. Then keep the proof.

    python prove.py new PROJECT G12             a row of the ledger (survey.py next PROJECT)
    python prove.py new PROJECT app/pay.py:88   or the function at a line, as before_merge.py prints it
    python prove.py run PROJECT 1
    python prove.py status PROJECT
    python prove.py rerun PROJECT               every kept proof again. Exit 1 if a bug is there

`new` writes PROJECT/.data-brain/03_test/proofs/<n>-<name>/plan.json: the server to stand in front
of, fresh data, the two actions, and what to look at afterwards. It fills in what it can find in
the project. What it cannot know is left as a word that starts with FILL, and listed. `run` hands
the plan to wire_test.py, and leaves result.json, RESULT.md, replay.html and test.sh beside it.

A proof names the functions it is about and remembers their text. When one of them changes, the
proof is called old: it says nothing about the new code until it is run again.

Fresh data for Postgres, without touching your own database:

    python prove.py start PROJECT postgres://user:pw@127.0.0.1:5432/shop

keeps a copy of today's data as shop_proof_start. Every try then gets a new copy called shop_proof.
The plan only ever names shop_proof. `see` leaves out columns that differ by themselves: times and
counters that the database hands out. Use a local server: an address elsewhere is refused.

Needs wire_test.py and survey.py beside this file, and psql for Postgres.
"""
import argparse, datetime, glob, hashlib, json, os, re, shlex, subprocess, sys, tempfile
from urllib.parse import urlsplit
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
WIRE = ("to", "also", "setup", "observe", "mode", "service", "hide", "good", "recover", "block", "limit", "actions")
ME = f'python3 {shlex.quote(os.path.abspath(__file__))}'
URL = re.compile(r"\b(postgres(?:ql)?|redis)://[^\s\"'`<>)]+")
PORTS = {"postgres": 5432, "redis": 6379}
READS = re.compile(r"process\.env\.(\w+)|environ(?:\.get)?\s*[\[(]\s*[\"'](\w+)|getenv\(\s*[\"'](\w+)|ENV(?:\.fetch)?\s*[\[(]\s*[\"'](\w+)|env\(\s*[\"'](\w+)")


class Stop(Exception): pass


# ---- Postgres: a starting point, a fresh copy, and a look -----------------------------------
def parts(url):
    u = urlsplit(url); name = u.path.lstrip("/")
    if not u.scheme.startswith("postgres") or not name: raise Stop(f"Not a Postgres address with a database name: {url}")
    if (u.hostname or "") not in ("127.0.0.1", "localhost", "::1"): raise Stop(f"{u.hostname} is not this machine. A proof makes and drops databases, so only a local server is used.")
    return u, name
def other(url, name):
    u, _ = parts(url); return f"{u.scheme}://{u.netloc}/{name}" + (f"?{u.query}" if u.query else "")
def psql(url, sql, must=True):
    r = subprocess.run(["psql", url, "-XAtq", "-v", "ON_ERROR_STOP=1", "-c", sql], capture_output=True, text=True)
    if r.returncode and must: raise Stop(r.stderr.strip() or "psql failed")
    return r.stdout if not r.returncode else None
def do_start(url):
    u, name = parts(url); begin = name + "_proof_start"; desk = other(url, "postgres")
    psql(desk, f'drop database if exists "{begin}" with (force)')
    if psql(desk, f'create database "{begin}" template "{name}"', False) is None:          # somebody is connected: copy it the slow way
        psql(desk, f'create database "{begin}"'); d = subprocess.run(f"pg_dump --no-owner {shlex.quote(url)} | psql -Xq -v ON_ERROR_STOP=1 {shlex.quote(other(url, begin))}", shell=True, capture_output=True, text=True)
        if d.returncode or "error" in d.stderr.lower(): raise Stop("Could not copy the database:\n" + d.stderr.strip()[-600:])
    n = psql(other(url, begin), "select count(*) from information_schema.tables where table_schema = any(current_schemas(false))").strip()
    print(f"Kept {name} as {begin}: {n} tables. Your own database is not touched again.")
def do_fresh(url):
    u, name = parts(url)
    if not name.endswith("_proof"): raise Stop(f"{name} does not end in _proof, so I will not drop it.")
    desk = other(url, "postgres")
    if "1" not in (psql(desk, f"select 1 from pg_database where datname = '{name}_start'") or ""): raise Stop(f"There is no starting point yet. Run once:\n  {ME} start PROJECT {other(url, name[:-6])}")
    psql(desk, f'drop database if exists "{name}" with (force)'); psql(desk, f'create database "{name}" template "{name}_start"')
def do_see(url, tables):
    for t in tables:
        if not re.fullmatch(r"\w+", t): raise Stop(f"Not a table name: {t}")
        real = (psql(url, f"select table_name from information_schema.tables where table_schema = any(current_schemas(false)) and (table_name = '{t}' or replace(table_name, '_', '') ~ ('{t.replace('_', '')}' || 's?$')) order by table_name <> '{t}', length(table_name) limit 2") or "").split()
        if real and real[0] != t: print(f"({t} is called {real[0]} here)"); t = real[0]                       # a model called fulfillment may live in order_fulfillment
        cols = (psql(url, f"select string_agg(quote_ident(column_name), ',' order by ordinal_position) from information_schema.columns where table_name = '{t}' and table_schema = any(current_schemas(false)) and data_type !~ 'timestamp|^date$|^time|interval' and coalesce(column_default, '') !~* 'nextval|uuid|random|now\\(' and is_identity = 'NO'") or "").strip()
        if not cols: print(f"{t}: no such table, or only columns that differ by themselves"); continue
        n = int(psql(url, f'select count(*) from "{t}"')); print(f"{t}: {n} rows" + (" (the first 200)" if n > 200 else ""))
        print(psql(url, f'select row_to_json(x) from (select {cols} from "{t}") x order by row_to_json(x)::text limit 200'), end="")


# ---- what the project can tell us ------------------------------------------------------------
def settings(P):
    """Addresses written down in the project, and the names of the environment values that the code reads."""
    found, reads = {}, set()
    for n in P.files():
        b = os.path.basename(n).lower(); conf = b.startswith(".env") or "compose" in b or b in ("settings.py", "database.yml", "schema.prisma", "config.py", "application.properties", "application.yml", "procfile", "makefile")
        code = os.path.splitext(n)[1].lower() in (".py", ".js", ".ts", ".mjs", ".rb", ".go", ".php", ".java", ".kt", ".cs")
        if not (conf or code) or ".data-brain" in n or os.path.getsize(os.path.join(P.root, n)) > 300000: continue
        t = open(os.path.join(P.root, n), encoding="utf-8", errors="replace").read()
        for m in URL.finditer(t) if conf else ():
            try: u = urlsplit(m[0]); u.port
            except ValueError: continue
            found.setdefault("postgres" if m[1].startswith("postgres") else "redis", u)
        for m in READS.finditer(t) if code else (): reads.add(next(x for x in m.groups() if x))
    if answers(P).get("postgres"): found["postgres"] = urlsplit(answers(P)["postgres"])
    return found, reads
def pg_url(u, port="$PORT"):
    if not u or not u.path.strip("/"): return "FILL_proof_database"              # prove.py start answers this one
    who = (u.username or "postgres") + (":$PGPASSWORD" if u.password else ""); name = u.path.strip("/")      # a password never goes into a file: it is read from PGPASSWORD when the plan runs
    return f"postgres://{who}@127.0.0.1:{port}/{name if name.endswith('_proof') else name + '_proof'}"
def env(P, reads, pg, place):
    """Point the program at our ports. If I cannot see how it finds its database, that is a blank: a wrong guess would let it write to the real one."""
    out, last, db = [], [], False
    for r in sorted(reads):
        k = "redis" if re.search("redis", r, re.I) else "postgres" if re.search(r"^(DB|DATABASE|PG|POSTGRES)", r, re.I) else None
        if k and k in place and re.search(r"(URL|URI|DSN)$", r, re.I): out.append(f"{r}={shlex.quote(pg) if k == 'postgres' else 'redis://127.0.0.1:' + place[k]}".replace("'", '"')); db |= k == "postgres"
        elif k and k in place and re.search(r"PORT$", r, re.I): out.append(f"{r}={place[k]}"); db |= k == "postgres"
        elif k and re.search(r"HOST$", r, re.I): out.append(f"{r}=127.0.0.1")
        elif k == "postgres" and re.search(r"(NAME|DATABASE)$", r, re.I) and "FILL" not in pg: out.append(f"{r}={pg.rsplit('/', 1)[1]}")
        elif r in ("PORT", "HTTP_PORT", "SERVER_PORT") and "APP_PORT" not in reads: last.append(f"{r}=$APP_PORT")
    if "postgres" in place and not db: out.insert(0, "FILL_setting_that_sends_the_program_to_the_proof_database")
    if "redis" in place and not any("redis" in x.lower() for x in out): out.insert(0, "FILL_setting_that_sends_the_program_to_the_proof_redis")
    return " ".join(out), " ".join(out + last)                      # for a command, and for the server
def top(P, name): return min((n for n in P.files() if os.path.basename(n) == name), key=lambda n: n.count("/"), default=None)
def server(P, f):
    """The command that starts the program on $APP_PORT."""
    root = P.root; t = open(os.path.join(root, f["path"]), encoding="utf-8", errors="replace").read(); manage = top(P, "manage.py")
    pkg = os.path.join(root, "package.json"); npm = os.path.exists(pkg) and "start" in (json.load(open(pkg)).get("scripts") or {})
    return (f"python3 {shlex.quote(manage)} runserver 127.0.0.1:$APP_PORT --noreload" if manage else "bin/rails server -p $APP_PORT" if os.path.exists(os.path.join(root, "bin", "rails")) else "npm start --silent" if npm else
            f"python3 {shlex.quote(f['path'])}" if "__main__" in t else f"node {shlex.quote(f['path'])}" if ".listen(" in t else "FILL_command_that_starts_the_server")
CURL = "curl -sf --max-time 20"
VERB = dict(create="POST", update="PUT", partial_update="PATCH", destroy="DELETE", delete="DELETE", index="GET", show="GET", list="GET", retrieve="GET", get="GET", put="PUT", patch="PATCH", post="POST")
def call(P, S, s):
    """One action as a command. Where the project follows a habit that I know, the command is written and only the arguments are left."""
    e, lab, path = s["entry"], S.label(s), s["path"]; cls, _, meth = lab.rpartition("."); meth = meth.lstrip("#"); word = re.sub(r"[^A-Za-z0-9]+", "_", lab).strip("_")
    if e and e[0] == "request": return request(e[1])
    if path.endswith(".py"):
        m = re.search(r"management/commands/(\w+)\.py$", path); manage = top(P, "manage.py"); mod = re.sub(r"/", ".", path[:-3]); base = os.path.dirname(manage) if manage else ""
        if base and mod.startswith(base.replace("/", ".") + "."): mod = mod[len(base) + 1:]
        if m and meth == "handle" and manage: return f"python3 {shlex.quote(manage)} {m[1]}"
        if meth in ("perform_mutation", "mutate") and cls: return CURL + f""" -X POST http://127.0.0.1:$APP_PORT/graphql/ -H "Content-Type: application/json" -d '{{"query": "mutation {{ {cls[0].lower() + cls[1:]}(FILL_arguments_of_{cls}) {{ __typename }} }}"}}'"""
        if re.search(r"View(Set)?$|APIView$", cls) or cls and meth in ("get", "post", "put", "patch", "delete"): return f"{CURL} -X {VERB.get(meth, 'POST')} http://127.0.0.1:$APP_PORT/FILL_path_to_{word}"
        py = f"python3 {shlex.quote(manage)} shell -c" if manage else "python3 -c"
        return f'{py} "from {mod} import {cls or s["name"]}; ' + (f'FILL_how_to_call_{word}"' if cls else f'{s["name"]}(FILL_arguments_of_{word})"')
    if path.endswith(".rb") and os.path.exists(os.path.join(P.root, "bin", "rails")):
        if re.search(r"Controller$", cls): return f"{CURL} -X {VERB.get(meth, 'POST')} http://127.0.0.1:$APP_PORT/FILL_path_to_{word}"
        if re.search(r"(Job|Worker)$", cls) and meth == "perform": return f'bin/rails runner "{cls}.perform_now(FILL_arguments_of_{cls})"'
        return f'bin/rails runner "FILL_how_to_call_{word}"'
    return f"FILL_command_that_runs_{word}"
def request(e):
    """'POST /buy/:id', '@app.route("/redeem/<code>", methods=["POST"])' and their relatives, as one curl."""
    m = re.search(r"\b(GET|POST|PUT|PATCH|DELETE)\b", e) or re.search(r"(Get|Post|Put|Patch|Delete)(?=Mapping|\(|\])", e) or re.search(r"\.(get|post|put|patch|delete)\(", e)
    p = re.search(r"[\"'`](/[^\"'`\s]*)[\"'`]", e) or re.search(r"(?:^|\s)(/\S*)", e)
    path = re.sub(r"<(?:\w+:)?(\w+)>|:(\w+)|\{(\w+)[^}]*\}", lambda x: "FILL_" + next(g for g in x.groups() if g), p[1]) if p else "/FILL_path"
    return f"curl -sf --max-time 20 -X {m[1].upper() if m else 'POST'} http://127.0.0.1:$APP_PORT{path}"


# ---- one proof -------------------------------------------------------------------------------
def load(folder):
    import survey as S, design
    P = S.Project(folder); P.load(); S.write_ledger(P); S.pages(P); design.build(P); return S, P
def text_sha(P, f): import survey as S; return S.text_sha(P.root, f)
def pick(S, P, ref):
    G = list(P.gaps.values()); own = lambda g: [g["a"]["f"], g["b"]["f"]] if g["kind"] == "pair" else [g["at"][3], g["start"]]
    if re.fullmatch(r"G\d+", ref): hit = [g for g in G if g["id"] == ref]
    else:
        path, _, line = ref.rpartition(":")
        if line.isdigit() and path: F = sorted((f for f in P.fn if f["path"] == path and f["line"] <= int(line) <= f["end"]), key=lambda f: f["end"] - f["line"])[:1]
        else: F = [f for f in P.fn if ref in (f["name"], S.label(f))]
        ids = {f["id"] for f in F}; hit = [g for g in G if own(g)[0]["id"] in ids] or [g for g in G if {f["id"] for f in own(g)} & ids]
    if not hit: raise Stop(f"No row of the ledger is about {ref}. See: survey.py next {P.root}")
    return max(hit, key=lambda g: (g["score"], g["kind"] == "pair")), own
def home(P): return os.path.join(P.out, "03_test", "proofs")
def proofs(P): return sorted((d for d in glob.glob(os.path.join(home(P), "*-*")) if os.path.isfile(os.path.join(d, "plan.json"))), key=lambda d: int(os.path.basename(d).split("-")[0]))
def find(P, n):
    hit = [d for d in proofs(P) if os.path.basename(d).split("-")[0] == str(n)]
    if not hit: raise Stop(f"No proof {n}. See: prove.py status {P.root}")
    return hit[0]
ONCE = ("FILL_proof_database", "FILL_command_that_starts_the_server", "FILL_setting_that_sends_the_program_to_the_proof_database", "FILL_setting_that_sends_the_program_to_the_proof_redis")
def answers(P):
    """What is the same for every proof of this project is asked once, and kept here."""
    f = os.path.join(home(P), "_project.json"); return json.load(open(f)) if os.path.exists(f) else {}
def known(P, plan):
    t = json.dumps({k: plan[k] for k in WIRE if k in plan})
    for k, v in sorted(answers(P).items(), key=lambda kv: -len(kv[0])):
        if k.startswith("FILL") and not v.startswith("FILL"): t = t.replace(k, json.dumps(v)[1:-1])
    if not answers(P).get("FILL_proof_database", "FILL").startswith("FILL"): t = re.sub(r"postgres(?:ql)?://[^\s\"\\]*\$PORT\d?/\w+_proof", lambda m: answers(P)["FILL_proof_database"], t)      # the address given to `start` wins over one found in a file
    return {**plan, **json.loads(t)}
def blanks(plan): return sorted(set(re.findall(r"FILL\w*", json.dumps({k: plan.get(k) for k in WIRE}))))

def do_new(S, P, ref):
    g, own = pick(S, P, ref); pair = g["kind"] == "pair"; found, reads = settings(P); row = S.oneline(g).split(" against ")[0]
    for d in proofs(P):
        if json.load(open(os.path.join(d, "plan.json")))["about"]["row"] == row: raise Stop(f"Proof {os.path.basename(d)} is already about this row.")
    starts = [g["a"]["start"], g["b"]["start"]] if pair else [g["start"]]; fs = own(g)
    T = list(dict.fromkeys(([g["thing"]] if pair else []) + [w[1] for f in fs for j in [f["id"], *f["down"]] for w in P.fn[j]["w"]]))[:4]          # what the two functions save: that is what we look at afterwards
    grows = {w[1][6:] for f in fs for j in [f["id"], *f["down"]] for w in P.fn[j]["w"] if w[1].startswith("redis:")} - {w[1][6:] for f in fs for j in [f["id"], *f["down"]] for w in P.fn[j]["w"] if "relative" not in w[3]}      # only ever counted up or down: it starts empty
    keys = [t[6:] for t in T if t.startswith("redis:")]; tables = [t for t in T if not t.startswith(("redis:", "cache:")) and re.fullmatch(r"\w+", t)]
    kinds = (["postgres"] if tables or not keys else []) + (["redis"] if keys or (not pair and "copy" in g["kind"]) else [])
    place = {k: "$PORT" if i == 0 else f"$PORT{i + 1}" for i, k in enumerate(kinds)}; addr = lambda k: f"127.0.0.1:{(found[k].port if k in found and found[k].port else PORTS[k])}"
    pg = pg_url(found.get("postgres"), place.get("postgres", "$PORT")); E, EW = env(P, reads, pg, place); ask = answers(P).get("sign_in", "")
    cmds = [call(P, S, s) for s in starts]; web = [s for s, c in zip(starts, cmds) if c.startswith(CURL)]
    cmds = [c.replace(CURL, f"{CURL} {ask}".rstrip(), 1) if c.startswith(CURL) else c if c.startswith("FILL") else f"{E} {c}".strip() for c in cmds]
    setup = ([f"{ME} fresh {shlex.quote(pg)}".replace("'", '"')] if "postgres" in kinds else []) + [f"redis-cli -p {place['redis']} del {k}" if k in grows else f"redis-cli -p {place['redis']} set {k} FILL_start_value_of_{re.sub(r'[^A-Za-z0-9]+', '_', k)}" if re.fullmatch(r"[\w:.-]+", k) else f"redis-cli -p {place['redis']} FILL_command_that_sets_the_keys" for k in keys or (["?"] if "redis" in kinds and not tables else [])]
    look = ([f"{ME} see {shlex.quote(pg)} {','.join(tables)}".replace("'", '"')] if tables else []) + [f"redis-cli -p {place['redis']} get {k}" if re.fullmatch(r"[\w:.-]+", k) else f"redis-cli -p {place['redis']} FILL_command_that_shows_the_keys" for k in keys]
    plan = dict(to=addr(kinds[0]), **({"also": [addr(k) for k in kinds[1:]]} if kinds[1:] else {}), setup=" && ".join(setup), observe=" ; ".join(look) or "FILL_command_that_prints_the_saved_data",
                mode="pause,kill" if pair else g["mode"], **({"service": f"{EW} {server(P, web[0])}".strip()} if web else {}),
                actions=dict(zip("AB", dict.fromkeys(cmds))),
                about=dict(row=row, gap=S.oneline(g), ledger=g["id"], why=S.why(g), made_at=design_sha(P), functions=[dict(where=S.where(f), at=S.at(f), text=text_sha(P, f)) for f in {f["id"]: f for f in fs}.values()]))
    n = max([int(os.path.basename(d).split("-")[0]) for d in proofs(P)] or [0]) + 1; d = os.path.join(home(P), f"{n}-{S.slug(S.label(fs[0]))[:40]}"); os.makedirs(d)
    json.dump(plan, open(os.path.join(d, "plan.json"), "w"), indent=1); once = {b: b for b in blanks(plan) if b in ONCE}
    if once.keys() - answers(P).keys(): json.dump({**once, **answers(P)}, open(os.path.join(home(P), "_project.json"), "w"), indent=1)
    reach = {S.label(s): [f"{S.label(P.fn[u])} ({S.at(P.fn[u])})" for u in sorted(s["up"])[:3]] for s in starts if not (s["entry"] and s["entry"][0] == "request")}
    plan = known(P, plan); contract(P, d, plan, reach); B = blanks(plan)
    print(f"Proof {n}: {S.oneline(g)}\n  {os.path.relpath(d, P.root)}/plan.json\n" + (f"  {len(B)} blanks to fill: {', '.join(B)}\n" + (f"  {len(set(B) & set(ONCE))} of them are the same for every proof of this project: answer those once, in proofs/_project.json\n" if set(B) & set(ONCE) else "") + "  Replace each one, then:" if B else "  Nothing to fill in. Read plan.json once, then:") + f"  prove.py run {P.root} {n}")
    if "postgres" in kinds and not answers(P).get("postgres"): print(f"  First keep a starting point: prove.py start {P.root} postgres://USER:PASSWORD@127.0.0.1:{found['postgres'].port or 5432 if 'postgres' in found else 5432}/{pg.rsplit('/', 1)[1][:-6] if 'FILL' not in pg else 'DATABASE'}")
def design_sha(P): return subprocess.run(["git", "-C", P.root, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "no-git"
def contract(P, d, plan, reach={}):
    a = plan["about"]; B = blanks(plan)
    open(os.path.join(d, "CONTEXT.md"), "w", encoding="utf-8").write(f"""---
provenance: generated
built_from: {a['made_at']}
---
# Proof: {a['gap']}

One job: run this one question until it is a bug with a replay, or clean with a reason.
Budget: about 4k tokens. Do NOT load the ledger or other proofs.

## Inputs
- plan.json, in this folder
{chr(10).join(f"- `{f['at']}`: {f['where'].split('::')[1]}, and what it calls" for f in a['functions'])}
- Why it was asked: {a['why']}
{chr(10).join(f"- No web address was found for {k}. It is called from: {', '.join(v) or 'nothing that I can see'}" for k, v in reach.items())}

## Process
1. {('Replace each blank in plan.json: ' + ', '.join(B) + '. Find the real value in the code, do not guess.') if B else 'Read plan.json. Do the two actions really reach the functions above?'}
2. Each action must succeed when it runs alone, and the starting data must let it do real work. The program must find its database through `$PORT` and the name that ends in `_proof`: if it reads its address somewhere else, it would write to the real one.
3. `prove.py run PROJECT {os.path.basename(d).split('-')[0]}`
4. It says that nothing was tested? Then the plan is wrong, not the code. Fix the plan.

## Outputs
result.json and RESULT.md, replay.html, test.sh. Written by the script.

## Human check
Watch replay.html. Could this happen on an ordinary day, and who would be hurt? If it is clean: did the two actions meet at all?
""")

def judge(code, tests):
    """Wrong saved data is a bug. The same data with other answers is a smaller thing, and gets its own name."""
    if code not in (0, 1): return "not tested"
    saved = lambda o: json.loads(o).get("state") if isinstance(o, str) and o[:1] == "{" else o
    bad = [l for x in tests for l in x["leads"]]
    if not bad: return "clean"
    return "bug" if any(saved(l["outcome"]) not in {saved(n) for n in x["normal"]} for x in tests for l in x["leads"]) else "answers"
SAY = {"bug": "BUG", "clean": "CLEAN", "answers": "SAME DATA, DIFFERENT ANSWERS", "not tested": "NOT TESTED"}
def do_run(S, P, d, quiet=False):
    plan = known(P, json.load(open(os.path.join(d, "plan.json")))); B = blanks(plan); n = os.path.basename(d).split("-")[0]
    if B: print(f"Proof {n} still has blanks: {', '.join(B)}\n  in {os.path.relpath(d, P.root)}/plan.json" + (", or once for the project in proofs/_project.json" if set(B) & set(ONCE) else "")); return 2
    if "$PGPASSWORD" in json.dumps(plan) and not os.environ.get("PGPASSWORD"): print("The plan reads the database password from PGPASSWORD. Set it and run again."); return 2
    also = [x for a in plan.get("also", []) for x in ("--also", a)]
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as t: json.dump({k: plan[k] for k in WIRE if k in plan and k != "also"}, t)
    r = subprocess.run([sys.executable, os.path.join(HERE, "wire_test.py"), "--plan", t.name, *also, "--json", "--show", os.path.join(d, "replay.html"), "--write-test", os.path.join(d, "test.sh")], cwd=P.root, capture_output=True, text=True); os.unlink(t.name)
    try: tests = json.loads(r.stdout) if r.stdout.strip() else []
    except ValueError: tests = []
    state = judge(r.returncode, tests)
    by = {S.where(f): f for f in P.fn}; fns = [dict(where=f["where"], text=text_sha(P, by[f["where"]]) if f["where"] in by else "") for f in plan["about"]["functions"]]
    res = dict(state=state, at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), commit=design_sha(P), functions=fns, error=r.stderr.strip()[-1500:] if state == "not tested" else "",
               tests=[dict(pair=x["pair"], mode=x["mode"], tried=x["tried"], bad=len(x["leads"]), normal=list(x["normal"])[:6], got=list(dict.fromkeys(l["outcome"] for l in x["leads"]))[:6]) for x in tests])
    json.dump(res, open(os.path.join(d, "result.json"), "w"), indent=1)
    L = [f"# Proof {n}: {SAY[state]}", "", plan["about"]["gap"], f"Run at {res['at']} on commit {res['commit']}.", ""]
    for x in res["tests"]:
        L.append(f"- {x['pair']}, {x['mode']}: {x['tried']} places tried, {x['bad']} went wrong")
        for g in x["got"][:3]: L += [f"  - got: `{g}`", f"  - a normal run gives: `{x['normal'][0] if x['normal'] else '?'}`"]
    L += (["", "Could not test:", "```", res["error"], "```"] if res["error"] else []) + ["", {"bug": "Watch replay.html. test.sh fails until this is fixed.", "answers": "The saved data is the same as after a normal run. What the callers were told is not. That is a bug if somebody acts on the answer: two people who are both told that they got the last seat. If it is fine, say what must hold: add \"good\": \"a regex that the right outcome matches\" to plan.json, and run again.", "clean": "Clean means: these two actions, at every place where they talk to the server, in these modes. It is not a promise about anything else.", "not tested": "Nothing is known yet. Fix the plan and run again."}[state]]
    open(os.path.join(d, "RESULT.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    if state in ("bug", "clean") and plan["about"].get("ledger"):
        tried = sum(x["tried"] for x in res["tests"]); subprocess.run([sys.executable, os.path.join(HERE, "survey.py"), "mark", P.root, plan["about"]["ledger"], state, f"proof {n}: {tried} places tried, {sum(x['bad'] for x in res['tests'])} went wrong"], capture_output=True)
    if not quiet: print("\n".join(L[:1] + L[4:]) + f"\n\n{os.path.relpath(d, P.root)}/")
    return {"bug": 1, "answers": 1, "not tested": 2}.get(state, 0)
def state(S, P, d):
    plan = known(P, json.load(open(os.path.join(d, "plan.json")))); B = blanks(plan); rp = os.path.join(d, "result.json")
    if B: return "to fill", f"{len(B)} blanks"
    if not os.path.exists(rp): return "ready", "not run yet"
    r = json.load(open(rp)); by = {S.where(f): f for f in P.fn}
    old = [f["where"].split("::")[1] for f in r["functions"] if f["where"] not in by or text_sha(P, by[f["where"]]) != f["text"]]
    return (r["state"], f"run on {r['commit']}") if not old else ("old", f"was {r['state']}, but {', '.join(old)} changed since. Run it again")
def do_status(S, P):
    D = proofs(P)
    if not D: print("No proofs yet. Start one: prove.py new PROJECT G12"); return 0
    for d in D: s, why = state(S, P, d); print(f"{os.path.basename(d).split('-')[0]:>3}  {s:10}  {json.load(open(os.path.join(d, 'plan.json')))['about']['gap'][:70]}\n     {'':10}  {why}")
    return 0
def do_rerun(S, P, only):
    worst = 0
    for d in [find(P, only)] if only else proofs(P):
        s, _ = state(S, P, d); n = os.path.basename(d).split("-")[0]
        if s in ("to fill",): print(f"{n:>3}  skipped: blanks in plan.json"); continue
        before = json.load(open(os.path.join(d, "result.json")))["state"] if os.path.exists(os.path.join(d, "result.json")) else None
        code = do_run(S, P, d, quiet=True); after = json.load(open(os.path.join(d, "result.json")))["state"]
        print(f"{n:>3}  {after:10}  " + {("bug", "clean"): "FIXED", ("answers", "clean"): "FIXED", ("bug", "answers"): "THE DATA IS FIXED. The answers still differ: read RESULT.md", ("answers", "answers"): "the answers still differ", ("clean", "bug"): "BROKEN: this was clean before", ("answers", "bug"): "BROKEN: the data was right before", ("bug", "bug"): "still a bug"}.get((before, after), "") + (f"\n     {json.load(open(os.path.join(d, 'result.json')))['error'].splitlines()[0] if after == 'not tested' else ''}" if after == "not tested" else "")); worst = max(worst, code)
    return worst

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("command", choices=["new", "run", "status", "rerun", "start", "fresh", "see"]); p.add_argument("rest", nargs="*"); o = p.parse_args(); r = o.rest
    try:
        if o.command == "fresh": do_fresh(r[0]); return
        if o.command == "see": do_see(r[0], r[1].split(",")); return
        if not r or not os.path.isdir(r[0]): raise Stop("Say which project: prove.py " + o.command + " PROJECT ...")
        if o.command == "start":
            do_start(r[1]); u, name = parts(r[1]); d = os.path.join(os.path.abspath(r[0]), ".data-brain", "03_test", "proofs"); os.makedirs(d, exist_ok=True); f = os.path.join(d, "_project.json")
            who = f"{u.username or 'postgres'}{':$PGPASSWORD' if u.password else ''}"; old = json.load(open(f)) if os.path.exists(f) else {}
            json.dump({**old, "postgres": f"postgres://{who}@127.0.0.1:{u.port or 5432}/{name}", "FILL_proof_database": f"postgres://{who}@127.0.0.1:$PORT/{name}_proof"}, open(f, "w"), indent=1); return
        S, P = load(r[0])
        if o.command == "new": do_new(S, P, r[1])
        elif o.command == "run": sys.exit(do_run(S, P, find(P, r[1])))
        elif o.command == "status": sys.exit(do_status(S, P))
        elif o.command == "rerun": sys.exit(do_rerun(S, P, r[1] if len(r) > 1 else None))
    except Stop as e: print(e, file=sys.stderr); sys.exit(2)
    except IndexError: print("Something is missing. See: prove.py --help", file=sys.stderr); sys.exit(2)


if __name__ == "__main__": main()
