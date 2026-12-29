# Prove: turn one question into a run

Use this when an alert, a brief or a ledger row needs an answer. A question that nobody runs stays a question for ever.

## Steps

1. **Start it.** `python scripts/prove.py new PROJECT G12`, or `PROJECT path/to/file.py:88` for the function at a line. It writes a folder with `plan.json`.
2. **Fill the blanks.** Every word that starts with `FILL` is something the script could not know. Find the real value in the code or the data. Do not guess.
   - An ID in an address: take one that exists in the starting data.
   - A command that runs a function with no web address: call it the way the project does, such as a task runner or a small script.
   - A starting value: choose one that makes the collision matter. One seat left, one coupon use left.
3. **Postgres only, once:** `python scripts/prove.py start PROJECT postgres://user:pw@127.0.0.1:5432/name`. It keeps today's data as `name_proof_start`. Every try gets a new copy called `name_proof`. The database called `name` is never written.
4. **Run it.** `python scripts/prove.py run PROJECT 1`. Each action must work alone first, or nothing is tested.
5. **Read the result**, then watch `replay.html`.
6. **Commit the folder.** `python scripts/prove.py rerun PROJECT` runs every proof again. Put it in CI: it exits 1 while a bug is there.

## What it fills in by itself

| Part of the plan | Where it comes from |
|---|---|
| the server to stand in front of | addresses in `.env`, compose files and settings |
| fresh data | Postgres: a copy of the starting point. Redis: one `set` per key, value left blank |
| the two actions | the web address of each function, as a `curl` |
| how to start the program | `manage.py`, `npm start`, or the file that listens |
| what to look at afterwards | the tables and keys that the two functions save |
| the mode | from the kind of question: pause, kill or lost |

`see` leaves out columns that differ by themselves: times, and numbers the database hands out. If a run still says that the outcome differs between two equal runs, add `"hide": "regex"` to the plan.

## The folder

```
.data-brain/03_test/proofs/
  _start.json     where the starting data came from. No password
  1-redeem/
    CONTEXT.md    the contract for this proof
    plan.json     what will be run. You edit this
    result.json   written by the run
    RESULT.md     the same, for people
    replay.html   plays each failure, step by step
    test.sh       fails while the bug is there
```

`python scripts/prove.py status PROJECT` reads the folders and says where each proof stands:

| State | Means | Next |
|---|---|---|
| to fill | blanks in `plan.json` | fill them |
| ready | never run | run it |
| bug | a run went wrong | watch the replay, fix, `rerun` |
| clean | no run went wrong | see below |
| not tested | the plan failed before any try | read `RESULT.md`, fix the plan |
| old | a function it is about has changed since | `rerun` |

`before_merge.py` reads these folders. An alert with a clean proof that is not old moves to "proven safe" and no longer fails the check. An alert with a bug proof points at its replay.

## What clean means

These two actions, at every place where they talk to the server, in these modes, with this starting data. Nothing more. Before you trust it, check that the two actions met: `RESULT.md` gives the number of places tried. Two places is thin. Did the action do real work, or did it stop early because the starting data gave it nothing to do?

## What bug means

One run ended in a state that no one-after-the-other order gives. It is a fault only if it breaks a rule that somebody cares about. Say what a customer would see.

## Limits

- Checked from start to end on two small programs: JavaScript with Redis, and Python with Postgres. One needed one blank, the other none. On a real project expect more: how to sign in, which IDs exist, how to start the server with its settings.
- Fresh data and the look afterwards are written for Postgres and Redis. For anything else, write `setup` and `observe` yourself.
- A password is never written to a file. The plan reads it from `PGPASSWORD`.
- Local servers only. Never point a proof at a database that people use.
