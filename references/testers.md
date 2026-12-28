# The testers

All do one thing: stop a real program at every gap, disturb it there, and compare the result with what one-at-a-time runs give. None of them judges harm; that is your job in find.md, step 4.

| The shared thing lives in | Use | A gap is |
|---|---|---|
| a database, queue or API | `scripts/wire_test.py`, any language | each trip over the network |
| two servers at once, such as a database and its cache | `wire_test.py --also HOST:PORT`, with `$PORT2` | each trip to either |
| one database call | `wire_test.py --mode inside`, Postgres and MySQL | each table the statement has touched |
| the memory of a JavaScript, TypeScript, Java, Go, Ruby, C, C++ or Rust program | `scripts/mem_test.py` | each `await`, line or memory access |
| the memory of a Python program | `scripts/gap_test.py` | each line, bytecode or `await` |

Start with the wire. `scripts/discover.py` finds the write actions you left off the list; `scripts/survey.py` does it for a whole project ([whole-project.md](whole-project.md)).

## Any language: wire_test.py
Write three or four small commands. Each connects to 127.0.0.1 on the port in `$PORT`.

1. `--setup` puts fresh data in a local, throwaway server. It runs before every try.
2. `--a` and `--b` run the real action through the project's own code. `--b` defaults to `--a`.
3. `--observe` prints what a user would care about, in a stable form: no times, no random IDs.

```
python scripts/wire_test.py --to 127.0.0.1:6379 \
  --setup 'redis-cli -p $PORT set stock 10' \
  --a 'node examples/languages/sell.js' \
  --observe 'redis-cli -p $PORT get stock'
```

- `pause` finds races, `kill` finds half-finished work, `lost` finds work done twice after a retry. `cross` stops both workers halfway; it is slower. `cut` breaks the connection once, to see whether errors are handled. Ask for `cross` and `cut` by name.
- A `lost` lead on a call that is not safe to repeat is real. The cure is an idempotency key, not a lock.
- If a project offers no small command, write a tiny program that calls its public API. Say so in the report.

**Choosing pairs.** Put every action that writes in a plan file and let it test all pairs: `--plan actions.json`. Then ask what you forgot:

```
python scripts/discover.py --plan actions.json --run "npm test" --src src/
```

It watches the real traffic of any command and reads the source, and lists each write that no planned action makes, with file and line. Exit code 1 means that the plan has a hole.

**Inside one call.** A stored function, a trigger or a long statement is one trip, so `pause` cannot open it. `--mode inside --db postgres://...` can: it puts temporary triggers on a throwaway database, stops the statement after it has touched a row, lets the other side finish, and removes the triggers. It cannot stop between two reads that touch no table it may watch; it then says that nothing was tested.

**A running app.** `--service "node server.js"` starts the real server and stops it at its own database trips while two requests overlap. This also shows races in the memory of that server, in any language, as long as it waits for the database between check and act.

**Show it.** Always add `--show replay.html`. It plays the failure with the real messages, so anyone can see it. Then `--write-test test.sh`, which fails now and passes once the bug is fixed.

## Inside Python: gap_test.py
```python
from gap_test import interleave, crash_retry, report
report(interleave(setup, a, b, observe, trace=["project/file.py"]))   # b runs inside every gap of a
report(crash_retry(setup, a, a, observe, trace=["project/file.py"]))  # a is killed in every gap, then redelivered
```
For asyncio use `interleave_async`, and `cancel_async` for a shutdown or timeout. Add `fine=True` to stop inside a line, `c=` for a third worker, and `show(...)` for the replay page. The file's header shows every option.

## Memory in other languages: mem_test.py
```
python scripts/mem_test.py scenario.ts --trace src/cache --show replay.html
```
Write a small scenario that calls the project's own code: `setup`, `a`, `b` (may be left out) and `observe`. The top of the script shows the form for each language. A is stopped at every gap in turn, B runs from start to end, and each try is a new process, so a failure can be replayed by number.

It works in steps, one thing after the other. Faults that need a processor to reorder memory still need `go test -race`, ThreadSanitizer, Loom or jcstress: run those as well for lock-free code. PHP shares no memory between requests; use the wire.

## Rules for all
- Local, throwaway copy and server only. Never a live system.
- Call the real functions. Fake only what is outside the project, and say what you faked.
- In a kill test, the calling code counts too: include the ack.
- Not visible: machines whose clocks disagree, reordering inside a processor, and any action that is on no list, in no source and in no traffic. Say so.
- Leave the test behind: `check(...)` in pytest, or `wire_test.py` in CI. It exits 1 on a lead and 2 when nothing was tested.
