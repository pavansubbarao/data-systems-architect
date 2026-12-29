#!/usr/bin/env python3
"""Read a whole project, however many modules, and list every place where two actions can collide.

    pip install -r scripts/requirements.txt
    python survey.py map PROJECT          builds PROJECT/.data-brain/, a small library of generated pages
    python survey.py next PROJECT         the most promising untested gaps, with the lines to read
    python survey.py bet PROJECT G12 70   before you test: how sure are you, in percent, that it is a bug
    python survey.py like PROJECT G12     after you proved one: where else is the same shape
    python survey.py mark PROJECT G12 clean "wire_test, 14 gaps tried"      also: bug, dead, blocked
    python survey.py status PROJECT       what is tested, what is not, what could not be read
    python survey.py show PROJECT orders  one stored thing, one module, or one function with its whole journey
    python survey.py read PROJECT         the next code that nobody has read yet, most important first
    python survey.py note PROJECT R7 "holds the row lock until commit, so two callers queue"
    python survey.py shard PROJECT --key customer_id     which statements would have to ask every shard
    python survey.py check PROJECT        is the workspace complete, and does every claim still point at real code

It parses Java, Kotlin, Scala, C#, Go, Python, JavaScript, TypeScript, Ruby, PHP, Rust, C and C++
with tree-sitter, plus MyBatis XML and .sql files. For each function it notes what it reads and
writes (SQL, ORM, Redis, queue, outside call), whether it locks, checks or opens a transaction, and
whom it calls. It follows calls up to where work starts: a request, a message, a timer, a program.
Then it pairs every two actions that write the same thing. Run `map` again after changes: only
changed files are read, and your marks are kept.

It finds candidates, it proves nothing. Every page says what it could not see.
"""
import argparse, collections, hashlib, json, os, re, signal, subprocess, sys, time
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from discover import REDIS, SQL, bare, finger, shape
VERSION = 38
EXT = {".java": "java", ".py": "python", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript", ".ts": "typescript", ".mts": "typescript", ".tsx": "tsx", ".go": "go", ".rb": "ruby", ".php": "php", ".cs": "c_sharp", ".kt": "kotlin", ".kts": "kotlin", ".rs": "rust", ".scala": "scala", ".c": "c", ".h": "c", ".cc": "cpp", ".cpp": "cpp", ".hpp": "cpp", ".cxx": "cpp"}
BLIND = {".ex", ".exs", ".erl", ".clj", ".swift", ".dart", ".pl", ".lua", ".fs", ".vb", ".groovy", ".hs", ".ml", ".vue", ".svelte", ".cbl", ".pls", ".pkb"}
BUILD = re.compile(r"(^|/)(pom\.xml|package\.json|go\.mod|Cargo\.toml|build\.gradle(\.kts)?|pyproject\.toml|setup\.py|composer\.json|mix\.exs|[^/]+\.(csproj|gemspec))$")
SKIP = re.compile(r"(^|/)(\.[^/]+|node_modules|vendor|dist|target|\.venv|venv|__pycache__|site-packages|third_party|generated)/|(^|/)(tests?|__tests__|specs?|testing|fixtures|mocks?|seeds?|seeders?|test[_-]?utils?|testlib|benchmarks?|e2e|examples?|docs?|integration-tests?|__mocks__|androidTest)/|[^/]*(Test|Tests|IT|Spec)\.(java|kt|scala|cs)$|(_test\.|\.test\.|\.spec\.|/test_|\.min\.|\.d\.ts$|_pb2?\.|\.pb\.)", re.I)
SKIP_CASE = re.compile(r"[^/]*(Test|Tests|TestCase|IT|Spec)\.(java|kt|scala|cs|groovy)$")
SKIP = re.compile(SKIP.pattern.replace(r"|[^/]*(Test|Tests|IT|Spec)\.(java|kt|scala|cs)$", ""), re.I)
FUNC = {"method_declaration", "constructor_declaration", "function_declaration", "function_definition", "function_item", "method_definition", "method", "singleton_method", "generator_function_declaration", "local_function_statement", "arrow_function", "function_expression", "func_literal", "generator_function", "function_signature_item", "anonymous_function"}
CLASS = {"class_declaration", "class_definition", "class", "interface_declaration", "impl_item", "module", "object_declaration", "record_declaration", "enum_declaration", "abstract_class_declaration", "trait_definition", "object_definition", "class_specifier", "struct_specifier", "trait_declaration", "struct_declaration"}
CALL = {"method_invocation", "call_expression", "call", "invocation_expression", "member_call_expression", "function_call_expression", "scoped_call_expression", "nullsafe_member_call_expression", "command"}
JOIN = {"binary_expression", "binary_operator", "concatenated_string", "binary", "additive_expression", "infix_expression"}
READS = re.compile(r"""\b(?:from|join)\s+(?:only\s+|lateral\s+)?((?:\$\{[^}]*\}\.?)?["`\[]?[A-Za-z_][\w.$"`\]]*)""", re.I)
NOTNAME = {"set", "skip", "of", "nowait", "select", "the", "a", "an", "this", "it", "all", "from", "if", "with", "values", "where", "and", "or", "in", "on", "to", "for", "by", "your", "that", "is", "dual", "unnest", "each", "generate_series", "lateral", "information_schema", "pg_catalog", "left", "right", "inner", "outer", "order", "group", "limit", "as", "not", "exists", "case", "when", "now", "current_date", "table", "into"}
W_VERB = re.compile(r"^(save|saveall|saveandflush|save_all|insert\w*|update\w*|upsert\w*|delete\w*|remove\w*|create|createmany|create_many|create_all|bulk_create|bulk_update|bulkwrite|bulkcreate|persist|merge|destroy\w*|softdelete|restore|increment|decrement|findoneandupdate|findoneanddelete|findoneandreplace|findbyidandupdate|findbyidanddelete|replaceone|get_or_create|update_or_create|find_or_create_by|firstorcreate|updateorcreate|add|addrange|updaterange|removerange|executeupdate|executedelete|store|batchinsert|batchupdate\w*|logicdelete\w*|truncate|touch|add_all|updates|updatecolumn|firstorinit)$", re.I)
SURE = re.compile(r"^(update_all|delete_all|insert_all|upsert_all|update_columns?|bulk_create|bulk_update|update_or_create|get_or_create|updateone|updatemany|insertone|insertmany|deleteone|deletemany|findoneandupdate|findoneanddelete|findbyidandupdate|findbyidanddelete|replaceone|createmany|bulkwrite)$", re.I)
R_VERB = re.compile(r"^(find|get|select|query|first|last|one|list|count|exists|fetch|load|read|search|page|all|where|filter|findone|findunique|aggregate|tolist\w*|single\w*)(\w*)$", re.I)
REPO = re.compile(r"(Repository|Repo|Mapper|Dao|DAO|Store|EntityManager)$")
MODEL = re.compile(r"\b(models\.Model|ApplicationRecord|ActiveRecord::Base|db\.Model|DeclarativeBase|SQLModel|Eloquent|extends\s+Model\b|\(Base\)|<\s*Base\b)")
SEND = {"publish", "convertandsend", "basicpublish", "sendmessage", "sendmessagebatch", "produce", "enqueue", "publishevent", "apply_async", "perform_async", "perform_later", "perform_in", "sendasync", "publishasync", "dispatch", "delay", "publishmessage", "send_message", "send_task", "sendtoqueue", "synchsend", "asyncsend", "emit", "send", "add"}
SENDER = re.compile(r"kafka|rabbit|producer|queue|sqs|sns|bus\b|eventbus|topic|jms|amqp|publisher|nats|pubsub|stream(bridge)?$|dispatcher|event\w*service|rocketmq|channel|celery|task|job|worker|mailer", re.I)
SURESEND = {"convertandsend", "basicpublish", "sendmessagebatch", "apply_async", "perform_async", "perform_later", "send_task", "sendtoqueue", "send_message"}
OUTSIDE = re.compile(r"(^|\W)(axios|requests|httpx|resttemplate|webclient|httpclient|http\.(post|get|do|newrequest)|okhttp\w*|got|fetch|superagent|urllib\w*|stripe|twilio|sendgrid|faraday|httparty|net::http|curl_exec|guzzle|feign\w*|\w*restclient)\b", re.I)
LOCK = re.compile(r"\bfor\s+(update|no\s+key\s+update|share)\b|select_for_update|pessimistic_write|lockforupdate|with_lock|\.lock\(\s*(true|\{)|with\s*\(\s*updlock|clause\.locking|withlock\b|pg_(try_)?advisory\w*lock|get_lock\(", re.I)
MUTEX = re.compile(r"\b(trylock|setifabsent|redlock|acquirelock|tryacquire|lockinterruptibly|setnx)\b|redissonclient|@lock4j|@distributedlock|@redislock|\.(lock|acquire)\(\)|['\"]nx['\"]", re.I)
TX = re.compile(r"@transactional|\btransactions?\s*(?:\(|\.\s*(?:atomic|begin|commit|rollback|run|execute|on_commit|mark|create|with|set))|\btransaction(?:al|manager|scope|template|operator|runner|wrapper|helper|util|status|definition|provider|context|service|sync)\w*\s*[.(]|\.transaction\s+do\b|\$transaction|\batomic\b|begintx|begin_nested|\bwithtransaction|transactiontemplate|inTransaction|\.begin\(|db::transaction|begintransaction|createsavepoint", re.I)
ENTRY = [("request", re.compile(r"@(Request|Get|Post|Put|Patch|Delete)Mapping\b|@(GET|POST|PUT|DELETE|PATCH)\b|@(Get|Post|Put|Patch|Delete)\(|\[Http(Get|Post|Put|Patch|Delete)|@\w+\.(route|get|post|put|patch|delete|websocket)\(|@api_view|@(Query|Mutation)(Mapping)?\(|\[Route\(")),
         ("message", re.compile(r"@(Kafka|Rabbit|Jms|Sqs|RocketMQMessage|Stream|Pulsar)Listener|@(TransactionalEvent|Event)Listener|@(MessagePattern|EventPattern|OnEvent|Process|Processor|RabbitSubscribe|SqsMessageHandler)\b|@(shared_task|\w+\.task)\b|@StreamListener|@receiver\(|@app\.task")),
         ("timer", re.compile(r"@(Scheduled|Schedules|XxlJob|Cron|Interval|Timeout|ElasticScheduled|Every)\b|@periodic_task|@repeat_every|@\w+\.scheduled_job", re.I))]
ROUTE = re.compile(r"(?:^|\W)(app|router|route|server|fastify|api|\w*router|\w*routes?|r|mux|e|g|group)\.(get|post|put|patch|delete|all|handlefunc|handle)$", re.I)
SUBSCRIBE = re.compile(r"\.?(subscribe|consume|on|process|addlistener|register_consumer|consumer|queuesubscribe|basicconsume)$", re.I)
TIMER = re.compile(r"(^|\.)(setinterval|schedule\w*|cron\w*|every|addfunc|scheduleatfixedrate|schedulewithfixeddelay|add_job|recurringjob\w*)$", re.I)
REDIS_LOOK = {"get", "hget", "hgetall", "mget", "exists", "llen", "scard", "zscore", "zcard", "hexists", "sismember", "strlen", "hlen", "getrange"}
REDIS_PUT = {"set", "hset", "mset", "hmset", "setex", "psetex", "lset", "getset", "setrange"}                  # they put a value over whatever is there
HOT = re.compile(r"pay|stock|inventor|balance|wallet|account|credit|coupon|quota|seat|ticket|lease|lock|job|queue|task|order|reserv|invoice|ledger|subscri|schedul|instance|state|status|counter|sequence|token|budget|refund", re.I)
snake = lambda s: re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", s).lower()

def languages():
    import tree_sitter as ts, importlib
    out = {}
    for l in sorted(set(EXT.values())):
        try:
            m = importlib.import_module("tree_sitter_" + ("typescript" if l == "tsx" else l)); f = {"typescript": "language_typescript", "tsx": "language_tsx", "php": "language_php"}.get(l, "language")
            out[l] = ts.Parser(ts.Language(getattr(m, f)()))
        except Exception: pass
    return out
PARSERS = None
def start():
    global PARSERS; PARSERS = languages()

# ---- one file -> facts. Runs in worker processes, result is plain data
def sql_facts(q):
    """[(verb, table, statement, flags)] and [tables read] for one string of SQL."""
    c = q = re.sub(r"--[^\n]*|/\*.*?\*/", " ", q, flags=re.S); c = re.sub(r"\b(into|update|from|join)(\s+(?:only\s+)?(?:\w+\.)?)\$?\{+\s*(?:[\w]+\.)*(\w+)[^{}]*\}+(?:\.(\w+))?", lambda m: m[1] + m[2] + (m[4] or m[3]), c, flags=re.I); c = re.sub(r"'(?:[^']|'')*'", "''", c); w = []
    if not re.search(r"\b(select|insert|update|delete|merge|replace|truncate|with)\b", c, re.I): return [], []
    low = re.sub(r"\s+", " ", c.lower()); flags = []
    where = low.split(" where ", 1)[1] if " where " in low else ""
    if LOCK.search(low): flags.append("lock")
    if re.search(r"on conflict|on duplicate key|insert ignore|insert or ignore|not exists|merge into", low): flags.append("once")
    if re.search(r"\b(status|state|version|lock_version|revision|stock|balance|quantity|qty|owner|token|holder|locked_by|flag|phase|amount|remain\w*|attempt\w*|epoch)\b\s*(=|>|<|in\b|is\b|!)", where): flags.append("condition")
    changed = set(re.findall(r"(\w+)\s*=(?!=)", low.split(" set ", 1)[1].split(" where ")[0])) if " set " in low else set()
    if changed & set(re.findall(r"(\w+)\s*(?:=|<|>|!|is\b|in\b)", where)) - {"id"}: flags.append("condition")          # the write checks the very thing it changes
    up = re.search(r"\bupdate (?:only )?(\S+)(?: as \w+| \w+)? set\b", low)
    if up and re.match(r"\s*with\b", low) and re.search(r"\bselect\b.*?\bfrom " + re.escape(up[1]) + r"\b", low[:up.start()]): flags.append("steps")
    if re.search(r"set .*?\b(\w+)\s*=\s*(?:\w+\.)?\1\s*[-+]", low): flags.append("relative")
    for v, p in SQL:
        for m in p.finditer(c):
            t = bare(m[1])
            if v == "truncate" and not re.search(r"TRUNCATE|truncate\s+table", m[0]): continue
            if t not in NOTNAME and len(t) > 1 and v != "call": w.append((v, t, finger(q), sorted(set(flags))))
    cols = re.search(r"\bselect\b(.*?)\bfrom\b", c, re.I | re.S)                         # "select the table you want from the list" is not SQL
    r = [bare(m[1]) for m in READS.finditer(c)] if cols and not re.search(r"\b(the|you|your|please|want|a|an|this|to|one|it)\b(?!\s*[.,(=])", re.sub(r"\bas\s+\w+", "", cols[1]), re.I) else []
    return w, [(t, "lock" in flags) for t in r if t not in NOTNAME and len(t) > 1]

def full_type(t):
    """Keeps what a general repository is for: IRepository<Order>."""
    m = re.match(r"\s*(?:[\w.]+\.)?(\w*(?:Repository|Repo|DbSet|Dao|Mapper|Model|Collection))\s*<\s*(?:\w+\.)*(\w+)", t); return f"{m[1]}<{m[2]}" if m else head_type(t)
def sql_functions(text, out):
    """Functions and procedures that live in the database: their bodies are code too."""
    for m in re.finditer(r"\bcreate\s+(?:or\s+replace\s+)?(function|procedure)\s+([\w.\"`]+)\s*\((.*?)(\$\w*\$)(.*?)\4", text, re.I | re.S):
        body, line = m[5], text.count("\n", 0, m.start()) + 1; f = dict(name=bare(m[2]), cls="", line=line, end=text.count("\n", 0, m.end()) + 1, calls=[], w=[], r=[], flags=[], entry=None, ids=[], sets=[], stm=[], cache=[], empty=False, types={}, sqlcalls=[], sqlfn=True)
        def named(k):                                                              # format('... %I ...', 't_' || p_queue) -> t_*
            args = [a.strip() for a in re.split(r",(?![^(]*\))", k[3])]; it = iter(a for a in args if a)
            return " ; " + re.sub(r"%(\d\$)?[Is]", lambda z: (lambda a: (re.match(r"'(\w+)'", a)[1] if re.match(r"'(\w+)'", a) else re.sub(r"\W.*", "", a) or "x"))(next(it, "x")), k[2].replace("''", "'")) + " ; "
        flat = re.sub(r"\bformat\s*\(\s*('|\$\w*\$)(.*?)\1\s*,(.*?)\)\s*(?=;|using|into|\|\|)", named, body, flags=re.S | re.I)
        for part in re.split(r";", flat): w, rd = sql_facts(part); f["w"] += [[*x, "sql in a database function"] for x in w if x[1] not in ("x",)]; f["r"] += [[*x, "sql in a database function"] for x in rd]
        f["sqlcalls"] = sorted({n.lower() for n in re.findall(r"\b(?:\w+\.)?(\w+)\s*\(", flat)} - {f["name"]})[:80]
        if LOCK.search(flat): f["flags"].append("lock")
        if re.search(r"\bif\b|\bcase\b", flat, re.I): f["flags"].append("if")
        out["fns"].append(f)
def head_type(t): return re.sub(r"<.*|\[.*|[?&*]", "", t.strip()).split(".")[-1].split("::")[-1]

def read_file(job):
    root, rel, sha = job; ext = os.path.splitext(rel)[1].lower(); data = open(os.path.join(root, rel), "rb").read(); out = dict(sha=sha, fns=[], classes=[], consts={}, bad=False, blind=[], refs=[], tables=[])
    text = data.decode("utf-8", "replace")
    if ext == ".xml": return rel, mybatis(text, out)
    out["tables"] = [bare(next(x for x in m.groups() if x)) for m in re.finditer(r"\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([\w.\"`]+)|\b(?:pgTable|mysqlTable|sqliteTable|model\.define|sequelize\.define|mongoose\.model)\w*\(\s*[\"'`](\w+)", text) if len(text) < 1_500_000]
    if ext == ".prisma":
        for m in re.finditer(r"^model\s+(\w+)\s*\{(.*?)^\}", text, re.S | re.M): t = re.search(r'@@map\("([\w.]+)"', m[2]); out["classes"].append(dict(name=m[1], ups=[], table=t[1] if t else None, entity=None, model=True, tx=False, base="", line=text.count("\n", 0, m.start()) + 1, types={}))
        return rel, out
    if ext == ".sql": sql_functions(text, out) if len(text) < 1_500_000 else None; out["unique"] = [bare(m[1]) for m in re.finditer(r"\bcreate\s+unique\s+index\s+.*?\bon\s+(?:only\s+)?([\w.\"`]+)", text, re.I)]; return rel, out
    P = PARSERS.get(EXT[ext])
    if not P: out["bad"] = "no parser"; return rel, out
    if len(data) > 1_500_000 or (data and max(map(len, data.split(b"\n"))) > 20000): out["bad"] = "too large"; return rel, out
    tree = P.parse(data); T = lambda n: data[n.start_byte:n.end_byte].decode("utf-8", "replace"); lines = data.split(b"\n")
    out["imp"] = sorted({w for l in re.findall(r"^\s*(?:import|from|using|use|require\w*|const .*?require|\}\s*from|export .* from)\b[^\n]*(?:\n[^\n;]*){0,12}?(?:;|$)|^import\s*\([^)]*\)|^import\s*\{[^}]*\}[^\n]*", text, re.M) for w in re.findall(r"\w+", l)} & set(re.findall(r"\w+", text))) if text else []
    out["late"] = bool(re.search(r"^(?!\s*(//|\*|#)).*(\btransactionAware\(\)|setTransactionAware\(\s*true|TransactionAwareCache\w*)", text, re.M))      # the framework clears the cache after the commit
    out["redis"] = bool(re.search(r"redis|valkey", text, re.I)); out["bad"] = "syntax" if tree.root_node.type == "ERROR" else False
    top = dict(name="(top level)", cls="", line=1, end=len(lines), head="", calls=[], w=[], r=[], flags=[], entry=None, params="", ids=[], sets=[], stm=[], cache=[])
    def new(n, name, cls, pre):
        body = n.child_by_field_name("body"); cut = body.start_byte if body else n.end_byte; head = data[max(pre, n.start_byte - 1500 if pre < 0 else pre):cut].decode("utf-8", "replace")
        f = dict(name=name, cls=cls, line=n.start_point[0] + 1, end=n.end_point[0] + 1, calls=[], w=[], r=[], flags=[], entry=None, ids=[], sets=[], stm=[], cache=[], empty=body is None, types={})
        for k, p in ENTRY:
            m = p.search(head)
            if m: f["entry"] = [k, re.sub(r"\s+", " ", head[m.start():m.start() + 90]).split("\n")[0].split(") ")[0][:80]]; break
        for m in re.finditer(r"@(Cacheable|CacheEvict|CachePut)\s*\(([^\n]*)", head):
            nm = re.search(r"(?:value|cacheNames)\s*=\s*\{?\s*([\"']?[\w.:#-]+[\"']?)|^\s*([\"'][^\"']+[\"'])", m[2]); f["cache"].append(["fill" if m[1] == "Cacheable" else "clear", (nm[1] or nm[2]).strip("\"'") if nm else "(default)"])
        if TX.search(head): f["flags"].append("tx"); f["txl"] = [[f["line"], f["end"]]]
        if MUTEX.search(head): f["flags"].append("mutex")
        if LOCK.search(head): f["flags"].append("lock")
        for m in re.finditer(r"\b([A-Z][\w.]*(?:<[^>()]*>)?)\s+(\w+)\s*[,)=]|(\w+)\s*:\s*&?(?:mut\s+)?([A-Z]\w*)|(\w+)\s+\*?(?:\w+\.)?([A-Z]\w*)\s*[,)]", head): f["types"][m[2] or m[3] or m[5]] = full_type(m[1] or m[4] or m[6])
        out["fns"].append(f); return f
    def joined(n):
        s, q = [], [n]
        while q:
            x = q.pop(0)
            if is_str(x): s.append(clean(T(x)))
            elif x.type in JOIN or x.type in ("parenthesized_expression",): q = list(x.named_children) + q
            else: s.append("?")
        return " ".join(s)
    is_str = lambda x: x.is_named and ("string" in x.type or x.type in ("text_block", "heredoc_body", "encapsed_string")) and "content" not in x.type and "fragment" not in x.type and x.type not in ("string_type",)
    clean = lambda s: re.sub(r"\\n|\\t", " ", re.sub(r"^[a-zA-Z@$]{0,3}(\"\"\"|'''|r?#*\"|\"|'|`)|(\"\"\"|'''|\"#*|'|`)$", "", s))
    def use(f, s, line=0):
        if len(s) < 9: return
        w, r = sql_facts(s); f["sqlcalls"] = f.get("sqlcalls", []) + [n.lower() for n in re.findall(r"\b(?:\w+\.|\}\.)?([a-z]\w{2,})\s*\(", s)][:12]
        f["w"] += [[*x, "sql"] for x in w]; f["r"] += [[*x, "sql"] for x in r]
        if w or r: f["stm"].append([line, finger(re.sub(r"--[^\n]*|/\*.*?\*/", " ", s, flags=re.S)), [x[:2] for x in w], sorted({x[0] for x in r})])
        if not w and not r and re.match(r"\s*(insert\s+into|update|delete\s+from|merge\s+into)\s+(\?|\$\{|\{|%s|\"?\s*$)", s, re.I): out["blind"].append([f["cls"], f["name"], f.get("_l", f["line"]), "the table name is built at run time"])
        if LOCK.search(s): f["flags"].append("lock")
    def call(n, f):
        args = n.child_by_field_name("arguments") or next((c for c in n.children if "argument" in c.type), None); end = args.start_byte if args else n.end_byte
        callee = data[n.start_byte:end].decode("utf-8", "replace").strip()
        if not args and n.type == "call" and EXT[ext] == "ruby": callee = T(n).split(" do ")[0].split("{")[0].strip()
        callee = re.sub(r"^(await|new)\s+", "", re.sub(r"<[^<>()]*>$", "", callee)); parts = re.split(r"\?\.|!\.|\.|->|::", callee); name = re.sub(r"\W", "", parts[-1])[:80]
        if not name or name[0].isdigit(): return
        recv = callee[:len(callee) - len(parts[-1])].rstrip(".->:?!").strip()[-160:]; a = T(args)[1:600] if args else ""; f["calls"].append([recv, name, a.strip()[:160], n.start_point[0] + 1])
    def handler(n):
        """A function given to router.post('/x', here) or setInterval(here)."""
        p = n.parent; hops = 0
        while p and hops < 4 and p.type not in CALL: p = p.parent; hops += 1
        if not p or p.type not in CALL: return None
        args = p.child_by_field_name("arguments") or next((c for c in p.children if "argument" in c.type), None)
        if not args: return None
        callee = data[p.start_byte:args.start_byte].decode("utf-8", "replace").strip(); lit = re.search(r"[\"'`]([^\"'`]{1,80})", T(args)[:200]); what = lit[1] if lit else ""
        if ROUTE.search(callee) and what: return ["request", f"{callee.split('.')[-1].upper()} {what}"]
        if TIMER.search(callee): return ["timer", callee[-40:]]
        if SUBSCRIBE.search(callee) and SENDER.search(callee): return ["message", f"{callee[-40:]} {what}"]
    def refs(n):
        """router.post('/x', createOrder): the name is an entry even though the body is elsewhere."""
        args = n.child_by_field_name("arguments") or next((c for c in n.children if "argument" in c.type), None)
        if not args: return
        callee = data[n.start_byte:args.start_byte].decode("utf-8", "replace").strip(); k = "request" if ROUTE.search(callee) else "timer" if TIMER.search(callee) else "message" if SUBSCRIBE.search(callee) and SENDER.search(callee) else None
        if k:
            lit = re.search(r"[\"'`]([^\"'`]{1,80})", T(args)[:200])
            for c in args.named_children:
                if c.type in ("identifier", "member_expression", "attribute", "selector_expression", "argument", "method_reference"): out["refs"].append([k, f"{callee.split('.')[-1]} {lit[1] if lit else ''}".strip(), re.split(r"\.|::", T(c))[-1]])
    stack = [(tree.root_node, top, "", False)]; seen = 0
    while stack:
        n, f, cls, inside = stack.pop(); t = n.type; seen += 1
        if t in CLASS and n.child_by_field_name("body") or t == "type_spec" or t == "type_declaration" and False:
            nm = n.child_by_field_name("name") or n.child_by_field_name("type"); name = head_type(T(nm)) if nm else "?"; b = n.child_by_field_name("body") or n; prev = n.parent if n.parent and n.parent.type == "decorated_definition" else n
            head = data[prev.start_byte:b.start_byte].decode("utf-8", "replace"); lead = T(b)[:6000] if EXT[ext] in ("python", "ruby", "php") else ""
            tb = re.search(r"@Table(?:Name)?\(\s*(?:(?:name|value)\s*=\s*)?\"([\w.]+)\"|\[Table\(\"(\w+)\"|__tablename__\s*=\s*[\"'](\w+)[\"']|db_table\s*=\s*[\"'](\w+)[\"']|table_name\s*=\s*[\"'](\w+)[\"']|\$table\s*=\s*[\"'](\w+)[\"']|@Entity\(\s*(?:\{\s*name:\s*)?[\"'](\w+)|@Document\(\s*(?:collection\s*=\s*)?\"(\w+)", head + lead)
            ups = [head_type(x) for x in re.findall(r"[A-Z]\w*(?:<[^>]*>)?", re.sub(r"^.*?\b" + re.escape(name) + r"\b(<[^>]*>)?", "", head.replace("\n", " "), count=1))][:8]
            gen = re.search(r"(?:Repository|Mapper|Dao|IService|ServiceImpl|DAO)\w*\s*<\s*(?:\w+Mapper\s*,\s*)?(\w+)", head)
            par = re.search(r"<\s*([\w:]+)|\(([^)]*)\)|\bextends\s+([\w.]+)|:\s*([\w., ]+)", re.sub(r"^.*?\bclass\s+" + re.escape(name), "", head + (" " + lead[:200].split("\n")[0] if EXT[ext] == "ruby" else ""), count=1, flags=re.S)); out["classes"].append(dict(name=name, parents=[head_type(x.strip()) for x in re.split(r",", next((g for g in par.groups() if g), ""))][:4] if par else [], ups=ups, table=next((bare(x) for x in tb.groups() if x), None) if tb else None, entity=gen[1] if gen else None, model=bool(tb or re.search(r"@Entity\b|@Document\b|@TableName", head) or MODEL.search(head + " " + lead[:700])), tx=bool(re.search(r"@Transactional", head)), base=(re.search(r"@RequestMapping\(\s*(?:value\s*=\s*)?\"([^\"]*)", head) or [None, ""])[1], line=n.start_point[0] + 1, types={}))
            cls = name; inside = False
        elif t in FUNC:
            nm = n.child_by_field_name("name"); anon = nm is None or t in ("arrow_function", "function_expression", "func_literal", "anonymous_function", "generator_function"); name = None
            if t == "function_definition" and nm is None and (d := n.child_by_field_name("declarator")): name = re.sub(r"\(.*", "", T(d), flags=re.S).split("::")[-1].strip("*& "); cls = cls or (re.split(r"::", T(d))[-2].split()[-1] if "::" in T(d).split("(")[0] else ""); anon = False
            elif not anon: name = T(nm)
            elif not inside:
                p = n.parent
                while p and p.type in ("parenthesized_expression", "call_expression", "arguments", "as_expression", "satisfies_expression") and not handler(n): p = p.parent
                if p and p.type in ("variable_declarator", "pair", "assignment_expression", "public_field_definition", "field_definition", "property_signature"): k = p.child_by_field_name("name") or p.child_by_field_name("key") or p.child_by_field_name("left") or p.child_by_field_name("property"); name = re.split(r"\.", T(k))[-1].strip("'\"#") if k else None
            h = handler(n) if anon else None
            if name or h:
                prev = n.parent if n.parent and n.parent.type == "decorated_definition" else n; pre = prev.start_byte; s = prev.prev_named_sibling
                while s and (s.type in ("decorator", "attribute_item", "annotation", "attribute_list")): pre = s.start_byte; s = s.prev_named_sibling
                if t == "method_declaration" and EXT[ext] == "go": rc = n.child_by_field_name("receiver"); m = re.search(r"\*?(\w+)(?:\[.*\])?\s*\)$", T(rc)) if rc else None; cls = m[1] if m else cls
                g = new(n, name or h[1], cls, pre)
                if h: g["entry"] = h
                if g["name"] in ("GET", "POST", "PUT", "PATCH", "DELETE") and re.search(r"(^|/)(route|\+server)\.\w+$", rel): g["entry"] = ["request", f"{g['name']} {os.path.dirname(rel)[-70:]}"]
                if g["name"] == "main" and not cls or re.search(r"static\s+void\s+main\b", T(n)[:200]): g["entry"] = g["entry"] or ["program", "main"]
                f, inside = g, True
        elif t in CALL: call(n, f); refs(n)
        elif t == "variable_declarator" and inside and (nm := n.child_by_field_name("name")) and (g := n.child_by_field_name("value")) and (k := re.match(r"(?:await\s+)?(?:new\s+)?([A-Z]\w+)\b", data[g.start_byte:g.start_byte + 120].decode("utf-8", "replace"))): f["types"].setdefault(T(nm), k[1])
        elif t in ("assignment", "assignment_expression", "augmented_assignment", "assignment_statement", "operator_assignment"):
            l = n.child_by_field_name("left"); m = re.match(r"^(\w+)(?:\.|->)(\w+)$", T(l)) if l and l.end_byte - l.start_byte < 80 else None
            v = re.match(r"^(\w+)$", T(l)) if l and l.end_byte - l.start_byte < 60 else None; g = n.child_by_field_name("right")
            if v and g and f is not top and (k := re.match(r"(?:await\s+)?(?:new\s+)?([A-Z]\w+)\b", data[g.start_byte:g.start_byte + 120].decode("utf-8", "replace"))): f["types"].setdefault(v[1], k[1])          # row = Order.find(id)
            if m and m[1] not in ("self", "this", "module", "exports", "window", "e", "event", "cls"): f["sets"].append([m[1], m[2], n.start_point[0] + 1, T(g)[:60] if g else ""])
        elif t in ("field_declaration", "property_declaration", "public_field_definition", "field_definition", "required_parameter", "property_parameter") and out["classes"] and not (inside and f is not top and t == "field_declaration"):
            m = re.search(r"(?:^|\s)((?:[a-z]\w*\.)*[A-Z]\w*(?:<[^;=]*>)?)\s+(\w+)\s*(?:[;=,)]|$)|(\w+)\s*[?!]?\s*:\s*((?:\w+\.)*[A-Z]\w*)", T(n)[:400])
            if m: out["classes"][-1]["types"][m[2] or m[3]] = full_type(m[1] or m[4])
        if t in JOIN and any(is_str(c) or c.type in JOIN for c in n.named_children):
            s = joined(n)
            if re.search(r"\b(select|insert|update|delete|merge)\b", s, re.I): (keep(n, s, f, inside, out, T), use(f, s, n.start_point[0] + 1)); 
            for c in n.named_children:
                if not is_str(c) and c.type not in JOIN: stack.append((c, f, cls, inside))
            continue
        if is_str(n):
            s = clean(T(n))
            if len(s) > 12 and re.search(r"\b(select|insert|update|delete|merge|truncate)\b", s, re.I): keep(n, s, f, inside, out, T); use(f, s, n.start_point[0] + 1)
            for c in n.named_children:
                if c.type in ("template_substitution", "interpolation", "interpolated_expression"): stack.append((c, f, cls, inside))
            continue
        if t in ("identifier", "constant") and re.match(r"[A-Z][A-Z0-9_]{3,}$|\w*(sql|query|stmt)$", T(n), re.I) and f is not top: f["ids"].append(T(n))
        stack += [(c, f, cls, inside) for c in reversed(n.named_children)]
    for f in out["fns"] + [top]:
        body = b"\n".join(lines[f["line"] - 1:f["end"]]).decode("utf-8", "replace") if f is not top else ""
        if TX.search(body): f["flags"].append("tx"); f.setdefault("txl", inside_transaction(body, f["line"]))
        elif len(re.findall(r"\.commit\(\)", body)) == 1 and not re.search(r"autocommit\s*=\s*True|auto_?commit\(true", body, re.I): f["flags"].append("tx")      # one commit at the end: the driver opened a transaction
        if MUTEX.search(body): f["flags"].append("mutex")
        if LOCK.search(body): f["flags"].append("lock")
        if re.search(r"\b(idempoten\w*|dedup\w*|already_?processed|processed_?(events?|messages?))\b", body, re.I): f["flags"].append("once")
        m = re.search(r"(\w+)\s*(?::=|=)(?!=)[^=\n;]{0,160}?(select_for_update|for update|lockforupdate|lock_for_update|pessimistic_write|\.lock\((?:true)?\))|\b(\w+)\.(lock!|with_lock|reload\(lock: true\))", body, re.I)
        if m:                                                                      # the row is locked, but nobody looks whether it is still what the caller saw
            v = m[1] or m[3]; rest = body[m.end():].partition("\n")[2]
            if v not in ("sql", "query", "qs", "queryset", "stmt", "q", "rows") and re.search(rf"\b{v}\b", rest) and not re.search(r"\b(find|get|fetch|first|select|reload|refresh)\w*\([\s\S]*\bif\b", rest) and re.search(r"save|update|create|delete|insert|[-+]=|destroy", rest) and not re.search(rf"\b(if|unless|elif|while|when|assert|switch|return\s+if|raise|throw|guard|exists?|match|case)\b[^\n]*\b{v}\b|\b{v}\b[^\n]*(\?|\bif\b|\bunless\b)|\b\w*(validate|check|ensure|assert|verify)\w*!?\(", rest, re.I): f["flags"].append("blindlock")
        if re.search(r"\b(\w+)\.(\w+)\s*[-+]=\s*[\w.(]|\b(\w+)\.(\w+)\s*=\s*\3\.\4\s*[-+]\s*\w|\.set(\w+)\(\s*\w+\.get\5\(\)\s*(?:[-+]|\.(?:add|subtract)\()", re.sub(r"\b(self|this|len|i|index|count|offset|total|result|logger)\.\w+\s*[-+]=[^\n]*|[-+]=\s*[\"'`f\[][^\n]*", "", body)): f["flags"].append("math")
        if marks_early(body): f["flags"].append("tooearly")
        if asks_in_the_update(body): f["flags"].append("asks")
        if re.search(r"\bpipeline\(|\bmulti\(\)|\.multi\b", body): f["flags"].append("pipe")
        if re.search(r"\bif\b|\bwhen\b|\bunless\b|\bswitch\b|\bguard\b", body): f["flags"].append("if")
        f["flags"] = sorted(set(f["flags"]))
    if top["calls"] or top["w"]: out["fns"].append(dict(top, entry=["program", "runs when the file is loaded"] if (top["w"]) else None, empty=False, types={}))
    return rel, out

def keep(n, s, f, inside, out, T):
    """SQL held in a constant outside any function: found again through the constant's name."""
    if inside: return
    p = n.parent
    for _ in range(4):
        if not p: return
        k = p.child_by_field_name("name") or p.child_by_field_name("left") or p.child_by_field_name("key")
        if p.type in ("const_spec", "var_spec"): k = p.child_by_field_name("name")
        if k: out["consts"][T(k).split(".")[-1]] = s[:3000]; return
        p = p.parent

def mybatis(text, out):
    ns = re.search(r"<mapper\s+namespace=\"([\w.]+)\"", text)
    if not ns: return out
    cls = ns[1].split(".")[-1]
    parts = {m[1]: m[2] for m in re.finditer(r"<sql\s+id=\"(\w+)\"[^>]*>(.*?)</sql>", text, re.S)}
    for m in re.finditer(r"<(insert|update|delete|select)\s+[^>]*?\bid=\"(\w+)\"[^>]*>(.*?)</\1>", text, re.S):
        body = re.sub(r"<include\s+refid=\"([\w.]+)\"[^>]*/>", lambda x: parts.get(x[1].split(".")[-1], " "), m[3]); q = re.sub(r"<!\[CDATA\[|\]\]>", "", body); q = re.sub(r"<set>", " set ", re.sub(r"<where>", " where ", q)); q = re.sub(r"<[^<>]+>", " ", q).replace("&lt;", "<").replace("&gt;", ">")
        w, r = sql_facts(q); ln = text.count("\n", 0, m.start()) + 1; out["fns"].append(dict(name=m[2], cls=cls, line=text.count("\n", 0, m.start()) + 1, end=text.count("\n", 0, m.end()) + 1, calls=[], w=[[*x, "sql"] for x in w], r=[[*x, "sql"] for x in r], flags=["lock"] if LOCK.search(q) else [], entry=None, ids=[], sets=[], stm=[[ln, finger(q), [x[:2] for x in w], sorted({x[0] for x in r})]] if w or r else [], cache=[], empty=False, types={}))
    return out

# ---- the whole project
THE_WORK = r"\b\w*(?:apply|credit|charge|refund|transfer|deliver|fulfil|grant|activate|provision|send|publish|dispatch|enqueue|perform_async)\w*!?\s*\("


def inside_transaction(body, first):
    """The lines that really sit between the start of a transaction and its end, read from the indentation or the commit."""
    L, out = body.split("\n"), []; deep = lambda l: len(l) - len(l.lstrip())
    for i, l in enumerate(L):
        if not TX.search(l) or re.search(r"commit|rollback|on_commit", l, re.I): continue
        end = next((j for j in range(i + 1, len(L)) if re.search(r"\bcommit\w*\s*\(|\bCOMMIT\b", L[j])), None) if re.search(r"begin|savepoint|autocommit", l, re.I) else None
        if end is None: end = next((j for j in range(i + 1, len(L)) if L[j].strip() and deep(L[j]) <= deep(l)), len(L)) - 1
        if end > i: out.append([first + i, first + end])
    return out


CACHE_AT = re.compile(r"(^|[.\->:$@_])(rails\.)?(_?\w*cache(manager|service|client|store|repository)?_?|caches\[[^\]]+\])$", re.I)
CACHE_FILL = re.compile(r"^(set\w*|put\w*|add|fetch|remember\w*|getorset\w*|getorcreate\w*|get_or_set|getoradd\w*|wrap|write)$", re.I)
CACHE_CLEAR = re.compile(r"^(delete\w*|del|forget\w*|remove\w*|invalidate\w*|evict\w*|clear\w*|bust\w*|expire\w*)$", re.I)


def cache_name(args):
    """"price:42", f"price:{id}" and `price:${id}` are the same copy: price."""
    m = re.match(r"\s*\(?\s*\[?\s*(?:[fbru]{0,2}|\$@?)([\"'`])(.*?)\1", args)
    if m: k = re.sub(r"[^\w]+$", "", re.split(r"[{%$#]|:(?=\d)", m[2])[0])
    else: m = re.match(r"\s*\(?\s*([A-Za-z_][\w.]*)", args); k = m[1].split(".")[-1].lower() if m else ""
    return k if len(k) > 2 else ""


def asks_in_the_update(body):
    """filter(active=False).update(active=True): the database checks and changes in one step, so only one caller wins."""
    for m in re.finditer(r"\.update(?:_all)?\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)", body):
        for k in re.findall(r"(\w+)\s*[=:](?!=)", m[1]):
            if re.search(r"(?:filter|exclude|where|\bQ)\s*\([^()]*(?:\([^()]*\)[^()]*)*\b" + re.escape(k) + r"(?:__\w+)?\s*[=:](?!=)", body[:m.start()]): return True
    return False


def marks_early(body):
    """Look a record up, stop if it is there, save that same kind of record, and only then do the outside work."""
    body = re.sub(r"(?m)^\s*(//|#|\*).*$|\b_?(?:logger|log|console|logging)\.\w+\(.*", "", body)
    for m in re.finditer(r"\b(\w+)(?:\.objects)?\.(?:get|find|filter|first|exists|where|select|lookup)\w*\??\s*\(", body, re.I):
        who, rest = m.group(1), body[m.end():]
        name = re.search(r"(\w+)\s*:?=\s*(?:await\s+)?[\w.]*$", body[:m.start()])
        line = body[body.rfind("\n", 0, m.start()) + 1:m.start()]
        if re.search(r"\bif\b", line) or re.search(r"\bif\b[^\n]*$", rest[:rest.find("\n")]):
            asks = re.search(r"exist|any\b|has[A-Z_]", body[m.start():m.end()] + rest[:rest.find("\n")], re.I) and not re.search(r"!\s*(?:\(|await|\w)|\bnot\b", line)
            stop = re.search(r"\breturn\b[^\n]*\n", rest[:400]) if asks else None
        elif name: stop = re.search(r"\bif\s*\(?\s*" + re.escape(name.group(1)) + r"\b\s*(?:!==?\s*(?:null|nil|undefined)|is not (?:null|None)|\)|:|\{|\n)(?:[^\n]*\n){1,6}?[^\n]*\breturn\b[^\n]*\n", rest[:900])
        else: stop = None
        if not stop: continue
        after = rest[stop.end():]
        proof = re.search(r"\b" + re.escape(who) + r"(?:\.objects)?\.(?:create|insert|save|add|store|record)\w*!?\s*\(", after, re.I)
        if proof and re.search(THE_WORK, after[proof.end():], re.I): return True
    return False


class Project:
    def __init__(self, root, out=None, dirs=None):
        self.root = os.path.abspath(root); self.out = out or os.path.join(self.root, ".data-brain"); self.dirs = dirs
    def files(self):
        p = subprocess.run(["git", "-C", self.root, "ls-files", "-z", "-co", "--exclude-standard"], capture_output=True)
        names = p.stdout.decode("utf-8", "replace").split("\0") if p.returncode == 0 and p.stdout else [os.path.relpath(os.path.join(d, f), self.root) for d, ds, fs in os.walk(self.root) for f in fs]
        return [n.replace(os.sep, "/") for n in names if n and os.path.isfile(os.path.join(self.root, n))]
    def load(self, quiet=False):
        t0 = time.time(); names = self.files(); os.makedirs(self.out, exist_ok=True); cache = {}; cp = os.path.join(self.out, "cache.json")
        try: c = json.load(open(cp)); cache = c["files"] if c.get("version") == VERSION else {}
        except (OSError, ValueError, KeyError): pass
        self.skipped = collections.Counter(); self.blindext = collections.Counter(); jobs, self.F = [], {}
        for n in names:
            e = os.path.splitext(n)[1].lower()
            if e in BLIND and not SKIP.search("/" + n): self.blindext[e] += 1
            if e not in EXT and e not in (".sql", ".xml", ".prisma"): continue
            if SKIP.search("/" + n) or SKIP_CASE.search(n): self.skipped["tests, examples, generated or vendored"] += 1; continue
            data = open(os.path.join(self.root, n), "rb").read()
            if e == ".xml" and b"<mapper" not in data[:3000]: continue
            sha = hashlib.sha1(data).hexdigest()
            if n in cache and cache[n]["sha"] == sha: self.F[n] = cache[n]
            else: jobs.append((self.root, n, sha))
        if jobs:
            if len(jobs) < 40: start(); done = map(read_file, jobs)
            else: pool = Pool(os.cpu_count(), start); done = pool.imap_unordered(read_file, jobs, chunksize=16)
            for rel, f in done: self.F[rel] = f
        json.dump(dict(version=VERSION, files={k: {a: b for a, b in v.items() if a != "impset"} for k, v in self.F.items()}), open(cp, "w")); self.read = len(jobs); self.modules(names); self.link(); self.seconds = time.time() - t0; return self
    def modules(self, names):
        homes = {os.path.dirname(n) for n in names if BUILD.search("/" + n) and not SKIP.search("/" + n)}; self.mod = {}
        inner = homes - {""}; code = [n for n in self.F]
        if len(inner) < 2 or self.dirs:
            depth = self.dirs or 0
            if not depth:
                for depth in range(1, 7):
                    if len({"/".join(n.split("/")[:-1][:depth]) for n in code}) >= min(8, max(2, len(code) // 25)): break
            homes = {"/".join(n.split("/")[:-1][:depth]) for n in code}
        for n in code:
            d = os.path.dirname(n)
            while d not in homes and d: d = os.path.dirname(d)
            self.mod[n] = d or "(root)"
    def link(self):
        """Joins the files: names to functions, repositories to tables, calls to callees, work to where it starts."""
        MIG = re.compile(r"(^|/)(migrations?|alembic|db/migrate|upgrades?|versions)/", re.I); newest = {}
        for path, f in sorted(self.F.items(), key=lambda t: (not MIG.search(t[0]), t[0])):          # a database function is often redefined; the last or the main definition counts
            for x in f["fns"]:
                if x.get("sqlfn"): newest[x["name"]] = path
        self.fn, self.by, cls, self.models, impl, consts, self.routes = [], collections.defaultdict(list), collections.defaultdict(list), {}, collections.defaultdict(set), collections.defaultdict(list), collections.defaultdict(list)
        for path, f in self.F.items():
            for c in f["classes"]:
                cls[c["name"]].append(c)
                if c["model"]: self.models[c["name"].lower()] = c["table"] or snake(c["name"])
                for u in c["ups"]: impl[u].add(c["name"])
            for k, v in f["consts"].items(): consts[k].append((path, v))
            for k, what, name in f["refs"]: self.routes[name].append([k, what, self.mod[path]])
        grown = {n for n, cs in cls.items() if any(c["model"] for c in cs)}; fresh = set(grown)     # a child of a model is a model
        while fresh:
            fresh = {k for u in fresh for k in impl.get(u, ()) if k not in grown and any(u in c.get("parents", ()) for c in cls[k]) and not REPO.search(k) and not re.search(r"(Serializer|Form|Admin|Factory|Manager|Type|Input|View|Error|Exception|Service|Test|Seeder|DTO|Request|Response)$", k)}; grown |= fresh
            for k in fresh:
                for c in cls[k]: c["model"] = True; self.models.setdefault(k.lower(), c["table"] or snake(k))
        table = lambda e: self.models.get(e.lower()) or snake(e); self.repo = {}; self.fam = collections.defaultdict(dict)
        for path, f in self.F.items():
            for c in f["classes"]:
                if c["model"]:
                    for g in ({"java", "javascript", "python", "go", "ruby", "php", "c_sharp"} if path.endswith(".prisma") else {family(path)}): self.fam[g][c["name"].lower()] = self.models[c["name"].lower()]
        for n, cs in cls.items():
            for c in cs:
                if c["entity"] and c["entity"] not in ("T", "E", "M", "ID"): self.repo[n] = table(c["entity"])
        self.blind = [[p, *b] for p, f in self.F.items() for b in f["blind"]]
        for path, f in self.F.items():
            C = {c["name"]: c for c in f["classes"]}; f["impset"] = set(f.get("imp", ()))
            for x in f["fns"]:
                if x.get("sqlfn") and newest.get(x["name"]) != path or MIG.search(path) and not x.get("sqlfn"): continue
                x = dict(x, models=self.fam[family(path)], imp=f["impset"], redis=f.get("redis"), path=path, mod=self.mod[path], id=len(self.fn), w=[list(w) for w in x["w"]], r=[list(r) for r in x["r"]], flags=set(x["flags"]), fx=[], down=set(), direct=set(), up=set(), ev=[], moves=[], stm=[list(z) for z in x.get("stm", [])]); c = C.get(x["cls"])
                if c and c["tx"]: x["flags"].add("tx")
                if x["entry"] and c and c["base"] and x["entry"][0] == "request": x["entry"] = [x["entry"][0], f"{c['base']} {x['entry'][1]}"]
                x["T"] = {**(c["types"] if c else {}), **x["types"]}; up = next((u for u in (c["ups"] if c else ()) if REPO.search(u) and u[:4] != "Base"), None)
                if up: x["T"].update(mybatisMapper=up, baseMapper=up)                # the general parent class calls it by a general name
                for i in set(x["ids"]) | {w for c in x["calls"] for w in re.findall(r"[A-Za-z_]\w+", c[2]) if w in f["consts"]}:
                    v = f["consts"].get(i) or (consts[i][0][1] if len(consts.get(i, [])) == 1 else None)
                    if v and x["name"] != "(top level)": w, r = sql_facts(v); x["w"] += [[*y, "sql"] for y in w]; x["r"] += [[*y, "sql"] for y in r]; (w or r) and x["stm"].append([next((c[3] for c in x["calls"] if i in c[2]), x["line"]), finger(re.sub(r"--[^\n]*|/\*.*?\*/", " ", v, flags=re.S)), [y[:2] for y in w], sorted({y[0] for y in r})])
                self.fn.append(x); self.by[x["name"]].append(x)
        self.children = impl; self.loose = collections.Counter()
        dbf = {n: [m for m in ms if m.get("sqlfn")] for n, ms in self.by.items() if any(m.get("sqlfn") for m in ms)}
        for x in self.fn: self.effects(x); x["down"] |= {m["id"] for n in x.get("sqlcalls", ()) for m in dbf.get(n, ())} - {x["id"]}
        for x in self.fn:
            for y in x["down"]: self.fn[y]["up"].add(x["id"])
        self.actors(); self.ledger()
    def effects(self, x):
        T = x["T"]; low = lambda s: s.lower()
        for l, q, w, rd in x["stm"]: x["ev"].append([l, "write" if w else "read", q])
        for recv, name, args, line in x["calls"]:
            last = re.split(r"\?\.|\.|->|::", recv)[-1]; var = re.sub(r"\(.*|\W", "", last); typ = T.get(var) or (T.get(var.lstrip("_")) if var else None) or (var if var[:1].isupper() else (var[:1].upper() + var[1:] if var else "")); n = low(re.sub("Async$", "", name)); full = f"{recv}.{name}"; done = False; typ, _, ent = typ.partition("<"); had = (len(x["w"]), len(x["r"]), len(x["fx"]))
            if CACHE_AT.search(recv) and not re.search(r"redis", recv, re.I) and (CACHE_FILL.match(name) or CACHE_CLEAR.match(name)):
                k = cache_name(args)
                if k: x["cache"] = [*x.get("cache", []), ["fill" if CACHE_FILL.match(name) else "clear", k]]; x.setdefault("cleared", []).append(line) if CACHE_CLEAR.match(name) else None
                if k and re.search(r"\b(ex|px|ttl|timeout|expir\w*|duration|max_?age|timespan)\b|,\s*\d[\d *_]*\)?\s*$", args, re.I): x["cachelim"] = True
                continue
            # Redis and queues
            if (re.search(r"redis|\brdb\b|jedis|opsfor|stringredistemplate|rediscache", full, re.I) or x["redis"] and re.search(r"(conn(ection)?|pipe(line)?|client|multi|tx|transaction|cache|^r|^p)$", re.sub(r"\(.*", "", last), re.I) and (n not in ("set", "delete", "copy", "append", "publish", "move", "persist", "rename", "restore", "expire", "del") or "pipe" in last.lower() or args[:1] in "\"'`f")) and (n in REDIS or n in ("setifabsent", "increment", "decrement", "leftpush", "rightpop", "convertandsend", "put", "delete", "setobject", "deleteobject")):
                lit = re.match(r"[^\"'`]{0,30}([\"'`])(.*?)\1", args); key = shape(lit[2]) if lit else redis_key(args.split(",")[0], x)
                x["w"].append(["redis " + n, "redis:" + key, "", ["once"] if n in ("setnx", "setifabsent") or re.search(r"['\"]nx['\"]|nx\s*[:=]\s*true", args, re.I) else ["relative"] if n.startswith(("incr", "decr", "hincr")) else [], "redis"]); done = True
            elif n in REDIS_LOOK and args[:1] in "\"'`" and (re.search(r"redis|\brdb\b|jedis", recv, re.I) or x["redis"] and re.search(r"(conn(ection)?|client|^r)$", re.sub(r"\(.*", "", last), re.I)):
                x["r"].append(["redis:" + shape(re.match(r"([\"'`])(.*?)\1", args)[2]) if re.match(r"([\"'`])(.*?)\1", args) else "redis:?", False, "redis"])
            elif n in SURESEND or n in SEND and SENDER.search(f"{last} {typ}") and (n != "add" or x["path"].endswith((".ts", ".js", ".mjs", ".tsx", ".php")) and re.search(r"queue$", last, re.I)): x["fx"].append(["message", full[-60:], line]); done = True
            elif OUTSIDE.search(full) and not re.search(r"router|app\.|server|request\.|req\.", recv, re.I): x["fx"].append(["outside call", full[-60:], line]); done = True
            if not done and (W_VERB.match(re.sub("Async$", "", name)) or R_VERB.match(name)): done = self.orm(x, recv, last, var, typ, name, args, line, ent)
            # who is called
            for k, a, b in (("write", x["w"], had[0]), ("read", x["r"], had[1]), ("send", x["fx"], had[2])):
                for z in a[b:]: x["ev"].append([line, k if z[0] != "outside call" else "outside", f"{z[0]} {z[1]}" if k == "write" else z[0] if k == "read" else z[1]])
            if re.match(r"(try_?)?lock$|^(try)?acquire$|setifabsent", name, re.I): x["ev"].append([line, "lock", full[-60:]])
            m = re.match(r"^set(\w*(?:Status|State|Phase|Stage))$", name); t = m and x["models"].get((typ or "").lower())
            if t: x["moves"].append([t, snake(m[1]), args.strip(" ()")[:60], "", line])
            if name in self.by:
                to = self.resolve(x, recv, typ, name, done)
                if to: x["ev"].append([line, "call", to])
        for obj, attr, line, val in x["sets"]:                                           # row = load(); row.state = "done"
            t = x["models"].get(obj.lower().replace("_", "")) or x["models"].get((T_of(x, obj) or "").lower()) or x["models"].get({"ti": "taskinstance", "dr": "dagrun"}.get(obj, ""))
            if t: x["ev"].append([line, "write", f"{t}.{attr} = {val}"]); x["moves"].append([t, attr, val, "", line])
            if t and not any(w[0] == f"set {attr}" and w[1] == t for w in x["w"]): x["w"].append([f"set {attr}", t, "", [], "orm, loaded object changed"])
    def orm(self, x, recv, last, var, typ, name, args, line, ent=""):
        t = how = None; write = bool(W_VERB.match(re.sub("Async$", "", name))) and not re.match(r"^(updatewrapper|createquery|createnativequery|create\w*wrapper|removeif)$", name, re.I)
        m = re.search(r"(?:\bprisma|\btx|\btrx|\bdb|\bclient|Context|_context|_db)\.(\w+)$", recv)
        if len(ent) > 1: t, how = x["models"].get(ent.lower()) or snake(ent), "orm"
        elif typ in self.repo: t, how = self.repo[typ], "orm"
        elif re.search(r"[\"'`](\w[\w.]*)[\"'`]\)", recv) and re.search(r"\b(knex|db|trx|table|from|collection|DB|supabase|into|getCollection)\b\w*\(", recv): t, how = bare(re.search(r"(?:knex|db|trx|table|from|collection|into|getCollection)\w*\(\s*[\"'`]([\w.]+)", recv, re.I)[1]) if re.search(r"(?:knex|db|trx|table|from|collection|into|getCollection)\w*\(\s*[\"'`]([\w.]+)", recv, re.I) else None, "orm"
        elif m and m[1].lower() not in ("query", "session", "manager", "connection", "database", "client", "raw", "schema", "tx"): t, how = x["models"].get(m[1].lower()) or x["models"].get(m[1].lower().rstrip("s")) or snake(m[1]), "orm"
        else:
            root = re.match(r"[\w@]+", recv); r = root[0].lstrip("@") if root else ""; arg = re.match(r"\s*&?(?:\[\])?(?:\w+\.)*(\w+)", args); a = arg[1] if arg else ""
            if r[:1].isupper() and r.lower() in x["models"]: t, how = x["models"][r.lower()], "orm"
            elif re.search(r"(session|manager|entitymanager|\bem|gorm|\bdb|\btx|repository|repo)$", last, re.I) or re.search(r"\b(db|tx|gorm)\b", recv):
                g = re.search(r"\.Model\(&?(?:\w+\.)?(\w+)|getRepository\(\s*(\w+)|<(\w+)>", recv + "." + name); e = (g and (g[1] or g[2] or g[3])) or T_of(x, a) or a
                if e and e.lower() in x["models"]: t, how = x["models"][e.lower()], "orm"
            elif r.lower() in x["models"] and (SURE.match(name) or re.match(r"^(save!?|update|delete|destroy|refresh_from_db|touch|increment|decrement)$", name, re.I)): t, how = x["models"][r.lower()], "orm, matched by variable name"
            elif T_of(x, r) and T_of(x, r).lower() in x["models"] and re.match(r"^(save|update|delete|destroy)$", name): t, how = x["models"][T_of(x, r).lower()], "orm"
        if not t and REPO.search(typ) and typ not in ("EntityManager",) and not (typ.endswith("Store") and family(x["path"]) == "javascript"):
            if any(self.method(c, name) for c in [typ, *self.children.get(typ, ())]): return False
            t, how = snake(REPO.sub("", typ)), "orm, table guessed from the class name"
            if not t: t = None
        if not t:
            if write and SURE.match(name): self.blind.append([x["path"], x["cls"], x["name"], line, f"{recv[-40:]}.{name}: which table?"])
            return False
        if self.method(typ, name) and not all(m["empty"] for m in self.by[name] if m["cls"] == typ): return False
        if any(m["w"] or m["r"] for m in self.by.get(name, []) if m["cls"] == typ): return False
        n = name.lower(); fl = (["once"] if re.search(r"or_?create|upsert|ignore", n) else []) + (["relative"] if re.search(r"incr|decr", n) or re.search(r"\$inc|\bF\(|increment:|(\w+)\s*=\s*\1\s*[-+]", args) else []) + (["condition"] if re.search(r"\b(status|state|version|stock|balance)\b", args, re.I) and re.search(r"updatemany|updateone|findoneandupdate|update_all|update\b", n) and not re.search(r"\bdata\s*:", args.split("where")[0]) and re.search(r"\b(status|state|version|stock|balance)\b", re.split(r"\bdata\s*:", args)[0], re.I) else [])
        if "asks" in x["flags"] and n.startswith("update"): fl.append("condition")
        (x["w"].append([n, t, "", fl, how]) if write else x["r"].append([t, bool(re.search(r"lock|forupdate", n + args, re.I)), how])); return True
    def method(self, c, name): return any(m["cls"] == c for m in self.by.get(name, ()))
    def resolve(self, x, recv, typ, name, isdb):
        c = [m for m in self.by[name] if m["id"] != x["id"] and (m.get("sqlfn") or family(m["path"]) == family(x["path"]))]
        if not c: return []
        own = recv in ("", "this", "self", "super", "cls", "$this", "this.self") or recv.lower().endswith("self")
        if own and x["cls"]: s = [m for m in c if m["cls"] == x["cls"] and m["path"] == x["path"]] or [m for m in c if m["cls"] == x["cls"]]
        elif own: s = [m for m in c if m["path"] == x["path"] and not m["cls"]]
        else: s = [m for m in c if m["cls"] == typ] if typ else []
        kids = {k for k in self.children.get(typ, ())} if typ and not own else set()
        s = s + [m for m in c if m["cls"] in kids]
        if not s and typ and typ not in self.children and not any(k for k in kids): s = [m for m in c if m["cls"].lower() in (typ.lower(), typ.lower() + "impl", typ.lower() + "service")]
        if not s and not isdb:
            near = [m for m in c if m["mod"] == x["mod"]]
            if len(name) > 5 and len(near) == 1 and (own or not near[0]["cls"] or T_of(x, typ) is None): s = near
            elif len(name) > 7 and len(c) == 1: s = c
            elif len(c) > 1 and len(name) > 5 and any(m["w"] for m in c): self.loose[name] += 1
        for m in s[:12]:
            x["down"].add(m["id"])
            if m["cls"] not in kids and (m["mod"] == x["mod"] or x["imp"] & {m["cls"], m["name"], typ, os.path.basename(m["path"]).split(".")[0], os.path.basename(os.path.dirname(m["path"]))}): x["direct"].add(m["id"])                       # calling an interface is not depending on every plugin behind it
        return [m["id"] for m in s[:12]]
    def actors(self):
        """Where work starts, and everything each start can reach."""
        for x in self.fn:
            if not x["entry"] and x["name"] in self.routes and len(self.by[x["name"]]) <= 3:
                near = [r for r in self.routes[x["name"]] if r[2] == x["mod"]] or (self.routes[x["name"]] if len(self.by[x["name"]]) == 1 else []); x["entry"] = near[0][:2] if near else None
        useful = {x["id"] for x in self.fn if x["w"]}; todo = list(useful)
        while todo:
            for u in self.fn[todo.pop()]["up"]:
                if u not in useful: useful.add(u); todo.append(u)
        starts = [x for x in self.fn if x["id"] in useful and (x["entry"] or not (x["up"] - {x["id"]}))]; reached = set(); self.start = []
        def walk(s):
            seen, q = {s["id"]: (0, None, "tx" in s["flags"], bool(s["flags"] & {"mutex"}))}, collections.deque([s["id"]])
            while q:
                i = q.popleft(); d, _, tx, mu = seen[i]
                if d >= 14: continue
                for j in self.fn[i]["down"]:
                    if j not in seen: y = self.fn[j]; seen[j] = (d + 1, i, tx or "tx" in y["flags"], mu or "mutex" in y["flags"]); q.append(j)
            return seen
        for s in starts: seen = walk(s); reached |= set(seen); self.start.append((s, seen))
        for i in sorted(useful - reached):                                          # circles that nothing outside calls
            if i not in reached: seen = walk(self.fn[i]); reached |= set(seen); self.start.append((self.fn[i], seen))
    def ledger(self):
        W, R = collections.defaultdict(list), collections.defaultdict(list); self.finds = []
        for s, seen in self.start:
            self.seen = seen; acts, reads, fx = [], [], []
            for i, (d, via, tx, mu) in seen.items():
                f = self.fn[i]
                for v, t, q, fl, how in f["w"]: acts.append(dict(start=s, f=f, verb=v, thing=t, q=q, flags=set(fl) | ({"lock"} if "lock" in f["flags"] else set()) | ({"mutex"} if mu else set()) | ({"once"} if "once" in f["flags"] and v.startswith("insert") else set()), tx=tx, how=how, via=via, seen=seen))
                for t, lock, how in f["r"]: reads.append((t, lock or "lock" in f["flags"], f))
                for k, what, line in f["fx"]: fx.append((k, what, line, f, tx))
            for a in acts: W[a["thing"]].append(a)
            for t, l, f in reads: R[t].append((s, f))
            rd = collections.defaultdict(list)
            for t, l, f in reads: rd[t].append((l, f))
            branch = any("if" in self.fn[i]["flags"] for i in seen)
            for a in acts:
                a["rmw"] = bool(rd.get(a["thing"])) and branch and not a["verb"].startswith("insert") and (a["how"] != "redis" or a["verb"].split()[-1] in REDIS_PUT and "pipe" not in a["f"]["flags"]) and not a["flags"] & {"lock", "mutex", "condition", "relative", "once"} and not any(l for l, _ in rd[a["thing"]])
                a["check_insert"] = bool(rd.get(a["thing"])) and branch and a["verb"].startswith(("insert", "save", "create", "add")) and not a["flags"] & {"once", "lock", "mutex"}
            db = [a for a in acts if a["how"] != "redis"]; msg = [z for z in fx if z[0] == "message"]; ext = [z for z in fx if z[0] == "outside call"]
            steps = {}                                                              # writes that one place makes one after the other
            ways = {}
            for a in acts: ways.setdefault(a["thing"], route(a)) if len(ways) < 40 else None
            W2 = list(ways.items())
            for i, (t, p) in enumerate(W2):
                for u, q in W2[i + 1:]:
                    c = [x for x, y in zip(p, q) if x == y]
                    if c and not seen[c[-1]][2]: steps.setdefault(c[-1], set()).update((t, u))
            for i, T in steps.items():
                f = self.fn[i]; self.find("several writes, no transaction", s, f"changes {', '.join(sorted(T)[:4])}{' and more' if len(T) > 4 else ''} one after the other; a crash in between leaves half", ("", "", f["line"], f), "F3", "P07", "kill", 2 if "pipe" in f["flags"] else 3)
            for i, (d, via, tx, mu) in seen.items():
                f = self.fn[i]
                if "tooearly" in f["flags"] and not tx and any(self.fn[j]["w"] for j in [i, *f["down"]]): self.find("marked done before it is done", s, f"{label(f)} saves the proof that it handled this, and does the work afterwards; if the work fails, the retry sees the proof and stops", ("", "", f["line"], f), "F3", "P08", "kill", 5)
                if "blindlock" in f["flags"] and via is not None and any("if" in self.fn[j]["flags"] for j in seen if j != i) and any(self.fn[j]["w"] for j in [i, *f["down"]]): self.find("locks, but never looks again", s, f"{label(f)} takes the lock and goes on without checking the state again; a second caller that waited does it all twice", ("", "", f["line"], f), "F5", "P07", "pause", 4)
            if db and msg and not any("outbox" in a["thing"] for a in db): self.find("two stores, one after the other", s, f"writes {names(db)}, then sends {msg[0][1]}", msg[0], "F3", "P11", "kill", 1 if re.search(r"event_?bus|event_?publisher|in_?memory", msg[0][1], re.I) else 4)
            if db and ext: z = next((z for z in ext if z[4]), None); self.find("outside call inside a transaction" if z else "outside call and a stored change", s, f"writes {names(db)}, and calls {(z or ext[0])[1]}", z or ext[0], "F3", "P08", "lost", 4 if z else 3)
            if s["entry"] and s["entry"][0] == "message" and any(a["verb"].startswith(("insert", "create", "save", "add")) and not a["flags"] & {"once"} for a in db): a = next(a for a in db if a["verb"].startswith(("insert", "create", "save", "add"))); self.find("a message can arrive twice", s, f"adds to {a['thing']} with no sign of a check for repeats", (0, 0, a["f"]["line"], a["f"]), "F3", "P11", "lost", 4)
        self.W, self.R = W, R; pairs = {}; self.copies()
        for thing, acts in W.items():
            by = {}
            for a in acts:
                k = a["f"]["id"]; b = by.get(k); K, O = (b["kinds"], b["mods"]) if b else (set(), set()); N = b["starts"] if b else set()   # one write in the code is one row, however many starts reach it
                if not b or (rank(a), bool(a["start"]["entry"]), -len(a["seen"])) > (rank(b), bool(b["start"]["entry"]), -len(b["seen"])): by[k] = b = a
                b["mods"] = O | {a["start"]["mod"]}; b["kinds"], b["starts"] = K | {kind(a["start"])}, N | {a["start"]["id"]}
            L = sorted(by.values(), key=lambda a: -rank(a)); sib = {bool(a["flags"] & {"lock", "condition", "mutex"}) for a in L if not a["verb"].startswith("insert")}
            weak = [a for a in L if a["rmw"] or a["check_insert"] or "steps" in a["flags"] or not a["flags"] and not re.match("insert|delete|remove|truncate|destroy|create|add", a["verb"])]
            for a in weak or L[:1]:                                                 # one row per careless write: its cure is the same, whoever the other side is
                best = None
                for b in sorted(L, key=lambda b: b is a): p = self.pair(thing, a, b, len(sib) == 2); best = p if best is None or p["score"] > best["score"] else best
                best["against"] = [b for b in L if b is not a]; best["rows"] = len(weak)
                if a not in weak: best["score"] = min(best["score"], 1); best["why"] = ["every write that I saw is guarded: run it once to be sure"]
                pairs[key("pair", thing, where(a["f"]) + a["verb"])] = best
        self.gaps = {**pairs, **self.finds_by()}
    def copies(self):
        """Which cached copies are made from which stored things, and which writers forget the copy."""
        F, C, lim = collections.defaultdict(set), collections.defaultdict(set), set()          # copy -> tables, function -> copies it clears or refills
        good = lambda k: k.startswith("redis:") and re.search(r"[a-z]{2}", k[6:]) and not k.startswith("redis:in ") and k != "redis:*"
        def below(i, d=4):
            seen, q = {i}, [(i, 0)]
            while q:
                j, e = q.pop()
                if e < d:
                    for n in self.fn[j]["down"] - seen: seen.add(n); q.append((n, e + 1))
            return seen
        for x in self.fn:
            fill = {f"cache:{n}" for k, n in x.get("cache", []) if k == "fill"}; touch = {f"cache:{n}" for k, n in x.get("cache", [])}
            for w in x["w"]:
                if w[4] == "redis" and good(w[1]):
                    touch.add(w[1])
                    if re.search(r"set|put|add|push", w[0]) and "ifabsent" not in w[0] and "nx" not in w[0]: fill.add(w[1])
            C[x["id"]] = touch
            if fill:
                T = {r[0] for i in below(x["id"], 2) for r in self.fn[i]["r"]} - {t for i in below(x["id"], 1) for _, t, *_ in self.fn[i]["w"]}
                for k in fill: F[k] |= T
                if x.get("cachelim") or any(re.search(r"\b(ex|px|ttl|timeout|expire\w*|duration)\b|setex", c[1] + " " + c[2], re.I) for c in x["calls"]): lim |= fill
        late = any(f.get("late") for f in self.F.values())
        self.made_from = {k: v for k, v in F.items() if v}; of = collections.defaultdict(set)
        for k, T in self.made_from.items():
            if len(T) <= 3: [of[t].add(k) for t in T]
        only_new = lambda f, t: all(w[0].startswith(("insert", "create", "add", "persist")) for w in f["w"] if w[1] == t)
        for s, seen in self.start:
            self.seen = seen; hit = set().union(*(C[i] for i in seen))
            for i, (d, via, tx, mu) in seen.items():
                f = self.fn[i]
                for v, t, *_ in f["w"]:
                    for k in sorted(of.get(t, set()) - hit): self.find("a copy nobody refreshes", s, f"changes {t}, but never clears or refills {k}, which is made from it" + (" (a time limit bounds how long it stays old)" if k in lim else "") + (". Only new rows: it matters if the copy is a list, or remembers that something was not there" if only_new(f, t) else ""), ("", k, f["line"], f), "F4", "P12", "pause", (2 if k in lim else 4) - 2 * only_new(f, t))
                shut = f.get("cleared"); inside = any(a <= l <= b for l in shut or [] for a, b in f.get("txl") or [])
                if (inside if shut and "tx" in f["flags"] else tx) and not late and any(k == "clear" for k, _ in f.get("cache", [])) and any(self.fn[j]["w"] for j in below(i)): self.find("copy cleared before the change is visible", s, f"clears {', '.join(n for k, n in f['cache'] if k == 'clear')} around a transaction: a reader can refill it with the old value before the commit", ("", "", f["line"], f), "F5", "P12", "pause", 4 if shut and inside else 3)
    def pair(self, thing, a, b, differ):
        s, why = 0, []; guard = lambda z: bool(z["flags"] & {"lock", "condition", "mutex"}); gone = lambda z: bool(re.match("delete|remove|truncate|destroy", z["verb"]))
        if a["rmw"]: s += 1 if gone(a) else 4; why.append(f"looks at it, then {'removes' if gone(a) else 'changes'} it with no lock or condition")
        elif a["check_insert"]: s += 2; why.append("looks first, then adds; only a unique rule in the database makes that safe")
        elif "steps" in a["flags"]: s += 3; why.append("one statement that reads first and writes later; another change can slip in between. Test it with --mode inside")
        else: why.append("writes without checking what is there now")
        if a["how"].startswith("orm") and re.match(r"save|updatebyid|updateasync|merge", a["verb"]) and not a["flags"] and guard(b) and not gone(b): s += 1; why.append("may put a whole old row over the other side's careful change")
        if differ and not guard(a) and guard(b) and not gone(a) and not gone(b) and not a["verb"].startswith("insert"): s += 3; why.append(f"{label(b['f'])} does check or lock")
        if not a["mods"] & b["mods"]: s += 1; why.append("the two are started by different modules")
        K = (a["kinds"] | b["kinds"]) - {"caller", "program"}
        if len(K) > 1 and K & {"timer", "message"}: s += 1; why.append("reached by " + " and ".join(sorted(K)))
        if HOT.search(thing): s += 1
        if a["check_insert"] and gone(b): s -= 1
        if gone(a) and b is not a and b["verb"].startswith("insert") and any(t == thing for i in b["seen"] for t, _, _ in self.fn[i]["r"]) or gone(a) and "once" in b["flags"]: s += 3; why.append(f"{label(b['f'])} finds the old row and relies on it while it is being removed")
        elif b["verb"].startswith("insert") and a["rmw"] and b is not a: s -= 2                          # a new row does not disturb an old one
        if "guessed" in a["how"] or "variable" in a["how"]: s -= 1
        if "math" in a["f"]["flags"] and a["rmw"]: s += 2; why.append("works out the new number in memory and saves it over whatever is there")
        held = [i for i in route(a)[:-1] if self.fn[i]["flags"] & {"lock"}]
        if held and a["rmw"]: s -= 2; why.append(f"but {label(self.fn[held[-1]])} above it takes a lock: does that lock cover this row?")
        if a["verb"].startswith(("insert", "create")) and b["verb"].startswith(("insert", "create")) and re.search(r"(histor(y|ies)|_logs?|audits?|activities)$", thing): s = min(s, 1)      # a diary only grows
        if a["kinds"] <= {"program"}: s -= 2
        if a["f"]["path"].find("migrat") >= 0 and not a["f"].get("sqlfn"): s -= 4
        return dict(kind="pair", thing=thing, a=a, b=b, score=s, why=why)
    def find(self, kind_, s, what, at, fact, principle, mode, score): self.finds.append(dict(kind=kind_, start=s, what=what, at=at, fact=fact, principle=principle, mode=mode, score=score + (1 if HOT.search(what) else 0), seen=self.seen))
    def finds_by(self):
        out = {}
        for f in self.finds:
            k = key(f["kind"], where(f["at"][3]), f["at"][1] if isinstance(f["at"][1], str) else ""); g = out.setdefault(k, f); g.setdefault("starts", set()).add(f["start"]["id"])
            if len(f["seen"]) < len(g["seen"]): f["starts"] = g["starts"]; out[k] = f                 # keep the shortest way to it
        return out
def redis_key(a, x):
    """self.key inside Job and job.key elsewhere are the same thing: Job.key."""
    a = re.sub(r"\(.*|[^\w.:]", "", a)[:60]; m = re.match(r"(?:self|this)\.(.+)", a)
    if m and x["cls"]: return f"{x['cls']}.{m[1]}"
    p = a.split("."); return ".".join([p[-2][:1].upper() + p[-2][1:], p[-1]]) if len(p) > 1 else (f"in {label(x)}: {a}" if a else "?")
def T_of(x, v): return x["T"].get(v) if v else None
def names(acts): return ", ".join(sorted({a["thing"] for a in acts})[:4]) + (" and more" if len({a["thing"] for a in acts}) > 4 else "")
def rank(a): return 4 * a.get("rmw", False) + 2 * a.get("check_insert", False) + (not a["flags"]) + (not a["verb"].startswith("insert"))
def kind(f): return f["entry"][0] if f["entry"] else "caller"
def label(f): return (f["cls"] + "." if f["cls"] else "") + f["name"]
def where(f): return f"{f['path']}::{label(f)}"
def text_sha(root, f):
    """The text of one function, so that a proof or a note can tell when it has changed."""
    try: L = open(os.path.join(root, f["path"]), "rb").read().split(b"\n")[f["line"] - 1:f["end"]]
    except OSError: return ""
    return hashlib.sha1(b"\n".join(x.strip() for x in L)).hexdigest()[:12]
def at(f): return f"{f['path']}:{f['line']}"
def family(p):
    e = os.path.splitext(p)[1].lower(); l = EXT.get(e, e); return {"kotlin": "java", "scala": "java", ".xml": "java", "typescript": "javascript", "tsx": "javascript", "cpp": "c"}.get(l, l)
def key(*a): return hashlib.sha1("|".join(a).encode()).hexdigest()[:10]
def route(a):
    """The calls from where work starts down to the write."""
    out, i = [], a["f"]["id"]
    while i is not None: out.append(i); i = a["seen"][i][1]
    return out[::-1]

# ---- pages
LEDGER = os.path.join("03_test", "ledger.tsv")
def notes(P):
    p = os.path.join(P.out, LEDGER); d = {}; old = os.path.join(P.out, "ledger.tsv")
    if os.path.exists(old) and not os.path.exists(p): os.makedirs(os.path.dirname(p), exist_ok=True); os.replace(old, p)      # marks from an earlier version
    if os.path.exists(p):
        for l in open(p, encoding="utf-8").read().split("\n")[1:]:
            c = l.split("\t")
            if len(c) >= 7: d[c[1]] = dict(id=c[0], status=c[2], note=c[6])
    return d
def oneline(g): return f"{g['thing']}: {label(g['a']['f'])} against {label(g['b']['f']) if g['b'] is not g['a'] else 'itself'}" if g["kind"] == "pair" else f"{g['kind']}: {label(g['at'][3])}"
def why(g): return "; ".join(g["why"]) if g["kind"] == "pair" else g["what"]
def write_ledger(P):
    old = notes(P); top = max([int(v["id"][1:]) for v in old.values()] or [0]); rows = []
    for k, g in sorted(P.gaps.items(), key=lambda t: (-t[1]["score"], oneline(t[1]), t[0])):
        o = old.pop(k, None)
        if not o: top += 1; o = dict(id=f"G{top}", status="untested", note="")
        g["id"], g["status"], g["note"], g["key"] = o["id"], o["status"], o["note"], k; rows.append([o["id"], k, o["status"], str(g["score"]), oneline(g), why(g), o["note"]])
    for k, o in old.items():
        if o["status"] != "untested": rows.append([o["id"], k, o["status"], "-9", "gone from the code", "", o["note"]])
    clean = lambda s: re.sub(r"[\t\n]+", " ", s)
    os.makedirs(os.path.join(P.out, "03_test"), exist_ok=True)
    with open(os.path.join(P.out, LEDGER), "w", encoding="utf-8") as f: f.write("id\tkey\tstatus\tscore\tgap\twhy\tnote\n" + "".join("\t".join(map(clean, r)) + "\n" for r in rows))
def slug(s): return re.sub(r"[^\w.-]+", "_", s)[:90] or "root"
def page(P, name, text):
    p = os.path.join(P.out, name); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(text.rstrip() + "\n")
def cut(L, n, more): return L[:n] + ([f"- ... {len(L) - n} more: `{more}`"] if len(L) > n else [])
def pages(P):
    import shutil
    for d in ("modules", "stores"): shutil.rmtree(os.path.join(P.out, d), ignore_errors=True)
    for d in ("INDEX.md", "COVERAGE.md"): os.path.exists(os.path.join(P.out, d)) and os.remove(os.path.join(P.out, d))
    for d in ("modules", "stores", "journeys"): shutil.rmtree(os.path.join(P.out, "_map", d), ignore_errors=True)
    sha = subprocess.run(["git", "-C", P.root, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "no git"
    M = collections.defaultdict(lambda: dict(files=0, fns=0, w=set(), r=set(), starts=[], sends=0))
    for n in P.F: M[P.mod[n]]["files"] += 1
    for f in P.fn:
        m = M[f["mod"]]; m["fns"] += 1; m["w"] |= {w[1] for w in f["w"]}; m["r"] |= {r[0] for r in f["r"]}; m["sends"] += len(f["fx"])
    for s, seen in P.start: M[s["mod"]]["starts"].append((s, sorted({w[1] for i in seen for w in P.fn[i]["w"]})))
    gen = f"generated from {sha}; do not edit, run `survey.py map` again"; G = sorted(P.gaps.values(), key=lambda g: -g["score"]); act = [m for m in M if M[m]["w"] or M[m]["starts"]]
    page(P, "_map/INDEX.md", f"# The project on one page\n{gen}\n\n{len(P.F)} files, {len(M)} modules, {len(P.fn)} functions, {len(P.W)} stored things written, {len(P.start)} places where such work starts, {len(P.gaps)} gaps in the ledger.\n\n## Modules that change stored data\n| Module | Files | Starts | Writes | Reads |\n|---|---|---|---|---|\n" + "\n".join(f"| [{m}](modules/{slug(m)}.md) | {M[m]['files']} | {len(M[m]['starts'])} | {len(M[m]['w'])} | {len(M[m]['r'])} |" for m in sorted(act, key=lambda m: -len(M[m]["w"]))[:400]) +
         f"\n\n{len(M) - len(act)} other modules change nothing that this tool can see.\n\n## Things written by more than one module\n" + ("\n".join(f"- [{t}](stores/{slug(t)}.md): {', '.join(sorted({a['f']['mod'] for a in A})[:6])}" for t, A in sorted(P.W.items(), key=lambda x: -len({a['f']['mod'] for a in x[1]})) if len({a["f"]["mod"] for a in A}) > 1) or "- none seen"))
    bym, byt = collections.defaultdict(list), collections.defaultdict(list)
    for g in G:
        for m in ({g["a"]["start"]["mod"], g["b"]["start"]["mod"]} if g["kind"] == "pair" else {g["start"]["mod"]}): bym[m].append(g)
        if g["kind"] == "pair": byt[g["thing"]].append(g)
    line = lambda g: f"- {g['id']} [{g['score']}] {oneline(g)}: {why(g)}"
    for m in act:
        d = M[m]; page(P, f"_map/modules/{slug(m)}.md", f"# {m}\n{gen}\n\n## Work starts here\n" + ("\n".join(cut([f"- {kind(s)}: `{label(s)}` {at(s)}" + (f" ({s['entry'][1]})" if s["entry"] else "") + (f" writes {', '.join(w[:6])}" if w else "") for s, w in d["starts"]], 40, "survey.py show PROJECT " + m)) or "- nothing; other modules call it") + "\n\n## Writes\n" + (", ".join(f"[{t}](../stores/{slug(t)}.md)" for t in sorted(d["w"])) or "nothing") + "\n\n## Only reads\n" + (", ".join(sorted(d["r"] - d["w"])) or "nothing") + "\n\n## Gaps\n" + ("\n".join(cut([line(g) for g in bym[m]], 25, "ledger.tsv")) or "none"))
    for t, A in P.W.items():
        seen, L = set(), []
        for a in A:
            k = (a["f"]["id"], a["verb"])
            if k in seen: continue
            seen.add(k); S = sorted({f"{kind(b['start'])} {label(b['start'])}" for b in A if b["f"] is a["f"]}); L.append(f"- {a['verb']} in `{label(a['f'])}` {at(a['f'])}: {', '.join(sorted(a['flags'])) or 'no lock, no condition'}{', in a transaction' if a['tx'] else ''} ({a['how']})\n  started by {', '.join(S[:4])}{f' and {len(S) - 4} more' if len(S) > 4 else ''}" + (f"\n  `{a['q'][:170]}`" if a["q"] else ""))
        rd = sorted({f"`{label(f)}` {at(f)}" for _, f in P.R.get(t, [])}); page(P, f"_map/stores/{slug(t)}.md", f"# {t}\n{gen}\n\n## Written by\n" + "\n".join(cut(L, 40, f"survey.py show PROJECT {t}")) + "\n\n## Read by\n" + ("\n".join(cut(["- " + x for x in rd], 20, f"survey.py show PROJECT {t}")) or "- nobody that this tool can see") + "\n\n## Gaps\n" + "\n".join(cut([line(g) for g in byt[t]], 25, "ledger.tsv")))
    bad = collections.Counter(str(f["bad"]) for f in P.F.values() if f["bad"]); un = [s for s, _ in P.start if not s["entry"]]
    made = {t for f in P.F.values() for t in f["tables"]} | set(P.models.values()); silent = sorted(t for t in made if t not in P.W and t not in NOTNAME)
    page(P, "_map/COVERAGE.md", f"""# What this map cannot see
{gen}

- Files read: {len(P.F)}. Left out on purpose: {dict(P.skipped) or 'none'}.
- Files not understood: {', '.join(f'{v} ({k})' for k, v in bad.items()) or 'none'}.
- Code in languages with no parser here: {', '.join(f'{v} {k}' for k, v in P.blindext.most_common()) or 'none'}. **Read these by hand.**
- Work that starts nowhere visible: {len(un)} of {len(P.start)}. Nothing in the code calls these; a framework, a string or another repository might. Their kind is written as "caller".
- **Things this project defines but nobody is seen writing: {len(silent)} of {len(made)}.** {'A large part means that writes go through a layer that this tool does not understand. Do not trust the ledger to be complete here.' if len(silent) * 3 > len(made) else ''} {', '.join(silent[:40])}{' ...' if len(silent) > 40 else ''}
- Calls that could mean several functions and were not followed: {sum(P.loose.values())}{' (most often ' + ', '.join(n for n, _ in P.loose.most_common(6)) + ')' if P.loose else ''}.
- Table names marked "guessed" come from class or variable names. Check them.
- Never visible: triggers and procedures in the database, writes by other repositories, names built at run time, jobs set up outside the code. `discover.py --run` watches real traffic and catches part of this.

## Writes whose target is unknown ({len(P.blind)})
""" + ("\n".join(cut([f"- {p}:{l} `{(c + '.' if c else '') + n}`: {w}" for p, c, n, l, w in P.blind], 60, "cache.json")) or "none"))

def context(P, g):
    L = [f"{g['id']}  score {g['score']}  {oneline(g)}", f"   why     {why(g)}"]
    if g["kind"] == "pair":
        for n, a in (("A", g["a"]), ("B", g["b"])):
            if n == "B" and g["b"] is g["a"]: L.append("   B       the same action, at the same time"); continue
            L.append(f"   {n}       {kind(a['start'])}: " + " -> ".join(f"{label(P.fn[i])} ({at(P.fn[i])})" for i in route(a)) + (f"   and {len(a['starts']) - 1} other ways in" if len(a["starts"]) > 1 else "")); L.append(f"           {a['verb']} {a['thing']}: {', '.join(sorted(a['flags'])) or 'no lock, no condition'}{', in a transaction' if a['tx'] else ''}" + (f"\n           {a['q'][:200]}" if a["q"] else ""))
        L += ([f"   also against {', '.join(sorted({label(z['f']) for z in g['against'] if z is not g['b']})[:8])}"] if len(g["against"]) > 1 else []) + [f"   test    prove.py new PROJECT {g['id']} writes the plan. Add every action that A can meet"]
    else: L += [f"   starts  {kind(g['start'])}: {label(g['start'])} ({at(g['start'])})", f"   where   {g['at'][3]['path']}:{g['at'][2]}", f"   test    wire_test.py --only is not needed; use mode {g['mode']} ({g['fact']}, {g['principle']})".replace("--only is not needed; use mode", "mode")]
    return "\n".join(L)

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("command", choices=["map", "next", "mark", "status", "show", "read", "note", "shard", "check", "bet", "like"]); p.add_argument("project"); p.add_argument("rest", nargs="*"); p.add_argument("--out"); p.add_argument("--top", type=int, default=5); p.add_argument("--by-dir", type=int, metavar="DEPTH", help="use folders of this depth as modules"); p.add_argument("--module"); p.add_argument("--key"); p.add_argument("--budget", type=int, default=6000, help="read: about how many tokens of code to print"); p.add_argument("--json", action="store_true"); o = p.parse_intermixed_args()
    if hasattr(signal, "SIGPIPE"): signal.signal(signal.SIGPIPE, signal.SIG_DFL)                # so that `| head` ends quietly
    if not os.path.isdir(o.project): print(f"No such folder: {o.project}", file=sys.stderr); sys.exit(2)
    if not (langs := languages()): print("No parsers found. Run: pip install -r requirements.txt", file=sys.stderr); sys.exit(2)
    P = Project(o.project, o.out, o.by_dir)
    if o.command == "mark":
        if len(o.rest) < 2 or o.rest[1] not in ("clean", "bug", "dead", "blocked", "untested"): print("Use: mark PROJECT G12 clean|bug|dead|blocked|untested \"what was done\"", file=sys.stderr); sys.exit(2)
        if o.rest[1] != "untested" and len(o.rest) < 3: print("Say what was done, so that the next reader can trust it.", file=sys.stderr); sys.exit(2)
        f = os.path.join(P.out, LEDGER); L = open(f, encoding="utf-8").read().rstrip("\n").split("\n"); hit = 0
        for i, l in enumerate(L):
            c = l.split("\t")
            if c[0] == o.rest[0]: c[2] = o.rest[1]; c[6] = re.sub(r"\s+", " ", " ".join(o.rest[2:])); L[i] = "\t".join(c); hit = 1
        if not hit: print(f"No gap {o.rest[0]}", file=sys.stderr); sys.exit(2)
        open(f, "w", encoding="utf-8").write("\n".join(L) + "\n"); print(f"{o.rest[0]} is now {o.rest[1]}."); return
    import design
    P.load(); write_ledger(P); pages(P); design.build(P)
    if o.command in ("read", "note", "shard", "check", "bet", "like"): sys.exit(getattr(design, "do_" + o.command)(P, o))
    if not P.F: print("No source files that I can read.", file=sys.stderr); sys.exit(2)
    gi = os.path.join(P.out, ".gitignore"); open(gi, "w").write("cache.json\n"); G = sorted(P.gaps.values(), key=lambda g: (-g["score"], int(g["id"][1:]))); st = collections.Counter(g["status"] for g in G); mods = set(P.mod.values())
    unseen = len(({t for f in P.F.values() for t in f["tables"]} | set(P.models.values())) - set(P.W) - NOTNAME)
    if o.command == "map" and not o.json:
        print(f"{len(P.F)} files in {len(mods)} modules read in {P.seconds:.0f} s ({P.read} were new or changed).\n{len(P.fn)} functions, {len(P.W)} stored things written, {len(P.start)} places where that work starts.\n{len(G)} gaps in the ledger: {sum(g['score'] >= 5 for g in G)} strong, {sum(2 <= g['score'] < 5 for g in G)} medium, {sum(g['score'] < 2 for g in G)} weak.\nNot visible: {len(P.blind)} writes with an unknown target, {sum(P.blindext.values())} files in languages without a parser, {unseen} defined tables with no writer seen. See COVERAGE.md.\nPages: {P.out}/CLAUDE.md")
    elif o.command == "status": print(design.progress(P)); print(", ".join(f"{v} {k}" for k, v in st.most_common()) + f". Strong and untested: {sum(g['score'] >= 5 and g['status'] == 'untested' for g in G)}.\nCannot be seen: {len(P.blind)} unknown targets, {sum(P.blindext.values())} unread files, {sum(P.loose.values())} unclear calls."); [print(f"  {g['id']} {g['status']}: {oneline(g)}: {g['note']}") for g in G if g["status"] not in ("untested",)]
    elif o.command == "next":
        L = [g for g in G if g["status"] == "untested" and (not o.module or o.module in (([g["a"]["start"]["mod"], g["b"]["start"]["mod"]]) if g["kind"] == "pair" else [g["start"]["mod"]]))]; used, pick = collections.Counter(), []
        for g in L:                                                                 # spread over things, so one busy table does not fill the list
            k = g.get("thing") or g["kind"]
            if used[k] < 1: used[k] += 1; pick.append(g)
            if len(pick) >= o.top: break
        print("\n\n".join(context(P, g) for g in pick) or "Nothing left that is untested.")
    elif o.command == "show":
        w = " ".join(o.rest); hit = [f"{d}/{slug(w)}.md" for d in ("stores", "modules") if os.path.exists(os.path.join(P.out, "_map", d, slug(w) + ".md"))]
        if w and w.startswith("G") and w[1:].isdigit(): print("\n\n".join(context(P, g) for g in G if g["id"] == w) or "No such gap")
        elif hit: print("\n".join(open(os.path.join(P.out, "_map", h), encoding="utf-8").read() for h in hit))
        else:
            f = [x for x in P.fn if w in (x["name"], label(x))]
            for x in f[:3]: print("\n".join(design.journey(P, x)) + "\n")
            for x in f[:12]: print(f"{label(x)} {at(x)} [{x['mod']}] {kind(x)}\n  writes {[(a[0], a[1]) for a in x['w']]}\n  reads {sorted({a[0] for a in x['r']})}\n  calls {sorted({label(P.fn[i]) for i in x['down']})[:20]}\n  called by {sorted({label(P.fn[i]) for i in x['up']})[:20]}")
            if not f: print("Nothing by that name."); sys.exit(2)
    if o.json: print(json.dumps(dict(files=len(P.F), modules=len(mods), functions=len(P.fn), things=len(P.W), starts=len(P.start), blind=len(P.blind), seconds=round(P.seconds, 1), gaps=[dict(id=g["id"], score=g["score"], status=g["status"], gap=oneline(g), why=why(g), thing=g.get("thing"), starts=[where(g["a"]["start"]), where(g["b"]["start"])] if g["kind"] == "pair" else [where(g["start"])], kind=g["kind"]) for g in G])))

if __name__ == "__main__": main()
