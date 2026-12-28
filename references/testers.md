# The two testers

Both do one thing: stop a real program at every gap, disturb it there, and compare the result with what one-at-a-time runs give. Neither judges harm; that is your job in find.md, step 4.

| | `scripts/wire_test.py` | `scripts/gap_test.py` |
|---|---|---|
| Works on | any language | Python only |
| A gap is | each trip to a database, queue or API | each line, or each await |
| Disturbs with | second worker, kill, lost reply | second worker, kill, cancel |
| Sees | what reaches shared storage | also locks, caches and pools in memory |
| Needs | commands that take a port | importable functions |

Start with the wire. Use the other when the shared thing lives inside one Python process.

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

- `pause` finds races, `kill` finds half-finished work, `lost` finds work done twice after a retry.
- A `lost` lead on a call that is not safe to repeat is real. The cure is an idempotency key, not a lock.
- If a project offers no small command, write a tiny program that calls its public API. Say so in the report.
- One worker process with one connection gives the clearest numbering.

## Inside Python: gap_test.py
```python
from gap_test import interleave, crash_retry, report
report(interleave(setup, a, b, observe, trace=["project/file.py"]))   # b runs inside every gap of a
report(crash_retry(setup, a, a, observe, trace=["project/file.py"]))  # a is killed in every gap, then redelivered
```
For asyncio use `interleave_async`, and `cancel_async` for a shutdown or timeout. The file's header shows every option.

## Rules for both
- Local, throwaway copy and server only. Never a live system.
- Call the real functions. Fake only what is outside the project, and say what you faked.
- In a kill test, the calling code counts too: include the ack.
- Not visible to either: a race inside one database call, three workers at once, two machines whose clocks disagree. Test those by hand and label them so.
- Leave the test behind: `check(...)` in pytest, or `wire_test.py` in CI. It exits 1 on a lead and 2 when nothing was tested.
