# Data Systems Architect

[![test](https://github.com/pavansubbarao/data-systems-architect/actions/workflows/test.yml/badge.svg)](https://github.com/pavansubbarao/data-systems-architect/actions/workflows/test.yml)

**Find the bugs that only appear when two things happen at once, or when something dies halfway. For programs in any language that talk to a database, cache or queue server.**

Reading code often misses these bugs. This project runs your real program, stops it at every gap, and lets a second worker in or kills it there. Then it checks whether the result still makes sense.

Use it as a command, as a GitHub check, or as a skill that teaches an AI assistant to design, review and test data systems with proof.

## Try it in one minute

You need Python 3 and a throwaway Redis on port 6379. The program under test here is JavaScript.

```
git clone https://github.com/pavansubbarao/data-systems-architect && cd data-systems-architect

python3 scripts/wire_test.py --to 127.0.0.1:6379 --mode pause \
  --setup   'redis-cli -p $PORT set stock 10' \
  --a       'node examples/languages/sell.js' \
  --observe 'redis-cli -p $PORT get stock'
```

```
pause (others let in): 2 gaps tried, 1 gave a bad outcome
  normal  A then B, B then A: {"A": ["ok", "sold"], "B": ["ok", "sold"], "state": "8"}
  LEAD    {"A": ["ok", "sold"], "B": ["ok", "sold"], "state": "9"}
          at trip 1, steady. Replay: --only pause:1

          What happened at pause:1
            A     sends GET stock
            A     gets  $2 · 10
            --    Worker A is paused here. Not sent yet: SET stock 9
              B   sends GET stock
              B   gets  $2 · 10
              B   sends SET stock 9
              B   ok: sold
            --    Worker A goes on
            A     sends SET stock 9
            A     ok: sold
```

Two items were sold, but the stock went down by one. (Shortened here.)

## It shows the problem

- `--show replay.html` writes one web page that **plays the failure step by step**, with the real messages. Send it to someone who does not believe you.
- `--write-test test.sh` writes a script that fails while the bug is there and passes once it is fixed.

The page holds what your program sent. Sign-in messages are left out, but look before you share it.

## Why it works for any language

Programs change shared data by talking to a server: Postgres, MySQL, Redis, a message broker, an API. The tester stands on that connection. It never reads the messages, so it needs no driver and no change to your code.

| It asks | How | Typical cure |
|---|---|---|
| What if someone else gets in here? | `pause`: hold the message, run the second worker, go on | A lock, or one atomic step |
| What if we die before this is sent? | `kill`: stop the program, run it again | One transaction |
| What if both stop halfway? | `cross`: hold one, then the other, let both finish | Lock in one fixed order, or one atomic step |
| What if the connection breaks once? | `cut`: break it, let the program cope | Report the error, or retry safely |
| What if it worked but we never heard? | `lost`: deliver, drop the reply, run it again | An idempotency key |

## Check one change before you merge it

```
pip install -r scripts/requirements.txt
python3 scripts/before_merge.py path/to/project
```

```
1. coupon: redeem against itself
   What could happen  Two of these at the same moment can both act on the same old answer.
                      One change is lost, or a rule is broken.
   Where              views.py:5  redeem
   Usual cure         Do it in one conditional statement, or take the lock before reading.
   Prove it           wire_test.py --mode pause,kill
```

Then it describes each changed function that saves data: who else saves the same thing, what protects it, and what to ask. Nothing has to be running.

**How good is it?** We took 33 real fixes for races, in five projects it was not tuned on, and undid each one. The brief showed code from the fix in 22. A simple alert fired in only 3. So silence is not safety, and the brief is there to be read, by you or by your AI assistant. On 56 ordinary commits from three projects no alert fired.

It raises an alert for nine shapes of bug. Each one has a test in [tests/test_claims.py](tests/test_claims.py) that adds the bug, then the fix. Those tests are small Django programs: real code is harder, as the numbers above show.

## It writes the proof for you

A question is only worth something once it has been run. `prove.py` writes that run.

```
python3 scripts/prove.py new path/to/project server.js:14
```

```
Proof 1: redis:seats: POST /book against itself
  .data-brain/03_test/proofs/1-POST_book/plan.json
  1 blanks to fill: FILL_start_value_of_seats
```

It found the Redis address, how to start the server, the web address of the function and what to look at afterwards. It could not know how many seats to start with, so it asks. With one seat:

```
python3 scripts/prove.py run path/to/project 1

# Proof 1: BUG
- A + A, pause: 3 places tried, 1 went wrong
  - got:                A booked, B booked.   0 seats left, 2 sold
  - a normal run gives: A booked, B sold out. 0 seats left, 1 sold
- A + A, kill: 3 places tried, 1 went wrong
  - got:                0 seats left, nothing sold
```

(Shortened.) One seat, two tickets. And when the server dies halfway, the seat is gone but no ticket was sold. The folder now holds the replay page and a test.

- **It remembers.** Fix the code and `prove.py status` says the proof is old. `prove.py rerun` says `FIXED`. Put `rerun` in CI.
- **It stops repeating itself.** `before_merge.py` reads the proofs. A question that a run has cleared is listed as proven safe, until that code changes.
- **It tells data from talk.** Wrong saved data is a `bug`. Right data with other answers is called `answers`, and you decide.
- **It leaves your data alone.** For Postgres it works on a copy called `name_proof`. A password is never written to a file.

[examples/prove](examples/prove) runs this whole loop on two small programs, JavaScript with Redis and Python with Postgres. One needs one blank, the other none.

**On large projects it does less.** We tried it on 65 questions from 11 large open source projects. No plan came out complete: about 2 blanks were left per proof (which arguments, which web address), and about 1 more per project. One question was then taken to the end on a large Python project, with an AI assistant filling the blanks. It filled 2 blanks and corrected 2 of the tool's guesses. The run then showed a real fault through the project's own web server, in 11 minutes, and later showed that the fix holds. See [references/prove.md](references/prove.md).

## Recover the design of a whole project

```
pip install -r scripts/requirements.txt
python3 scripts/survey.py map path/to/project
```

It parses the code with tree-sitter (Java, Kotlin, Scala, C#, Go, Python, JavaScript, TypeScript, Ruby, PHP, Rust, C, C++, MyBatis and SQL files) and writes `.data-brain/`, a small library of pages in the project:

- **The design**: layers, circles, which module owns which data, which caches are copies of what
- **Journeys**: one request from its first line to its last change, step by step
- **States**: every place that moves a row from one state to another, and whether it looked first
- **A ledger** of collisions to test, and **what it could not see**. Read that page first

| Project | Language | Files | Time |
|---|---|---|---|
| Saleor | Python | 2,641 | 8 s |
| Mastodon | Ruby | 2,971 | 8 s |
| Apache DolphinScheduler (118 modules) | Java | 2,674 | 8 s |
| Gitea | Go | 2,377 | 14 s |
| Apache ShardingSphere (254 modules) | Java | 5,266 | 20 s |
| Keycloak | Java | 6,845 | 70 s |
| n8n | TypeScript | 15,677 | 81 s |

(Two processor cores. Later runs read only what changed.)

### It does not let you pretend

- `survey.py read` prints the next code that touches data and that nobody has read. `status` shows the count, so "we understand it" is a number. Changed code becomes unread again.
- `survey.py bet G12 70` makes you say how sure you are **before** the test. Later it tells you whether you see ghosts or are too kind to the code.
- `survey.py like G12` takes a proven bug, removes the names, and lists its relatives in the whole project.
- `survey.py check` fails when a rule or a report points at code that is no longer there.

## Shard it, cache it, or leave it alone

`scripts/fit.py` answers from your own traffic, one row per request, instead of from advice.

| Command | Tells you |
|---|---|
| `fit.py shard day.csv --keys customer_id,order_id` | how uneven the split is, which transactions it tears apart, and after how many machines more are useless |
| `fit.py cache day.csv --key product_id` | the hit rate for every cache size at once, how old the answers get, and what an empty cache does to your database |
| `fit.py load --rate 800 --work-ms 9 --workers 8` | waiting time, and how long a backlog lasts |
| `fit.py floor --measured-ms 900 --km 6000 --trips 7` | what light and wires need at the least, against what you spend |

The cache curve is exact for a cache that throws out what was used longest ago; the tests compare it with a real one for every size.

**Then attack the copy.** `wire_test.py --also` puts a database and its cache under the same test. In [examples/cache](examples/cache) the usual code, look, load, fill, leaves the old price in the cache for ever at 1 of 7 gaps.

## Test a running app, and every pair of actions

`--service "node server.js"` starts your real server and overlaps two requests inside it. It also shows races in the server's own memory, such as a coupon used twice. Try [examples/webapp](examples/webapp).

`--plan actions.json` takes a list of actions and tests **every pair**. In [examples/shop_plan.json](examples/shop_plan.json) it finds that selling while restocking also loses stock, which is easy to forget.

`examples/languages/try_all.sh` runs the same bug in JavaScript, Go, Rust, Java, Ruby, PHP and Bash.

**Did you forget an action?** `scripts/discover.py --plan actions.json --run "npm test" --src src/` watches real traffic, reads the source, and lists every write that no planned action makes.

## Look inside one call, and inside memory

- **One database call.** `--mode inside --db postgres://...` stops Postgres or MySQL in the middle of a stored function or a long statement. In [examples/inside](examples/inside), `pause` tries 5 gaps and finds nothing; `inside` tries 4, and all 4 sell an item without counting it.
- **Memory.** `scripts/mem_test.py` stops JavaScript and TypeScript at each `await`, Java, Go and Ruby at each line, and C, C++ and Rust at each access to memory. `examples/memory/try_all.sh` shows a bug and its fix in all seven.
- **Python** has its own: `scripts/gap_test.py`, line by line, or inside a line with `fine=True`. It covers threads, asyncio, a third worker and killed processes.

All of them write the same replay page.

## Check the settings

`python3 scripts/db_check.py postgres://...` (or `mysql://`, `redis://`, `kafka:server.properties`) asks a database about known traps: keys that run out of numbers, foreign keys too narrow for their target, replication slots that nobody reads, broken indexes, commits that are not on disk. Several rules come from public failure reports. It only reads settings and catalogs.

## Two real bugs, before and after

Both were already fixed by their projects. Earlier AI reviews of the same code, some using a previous version of this skill, missed both.

| Project | Bug | Before the fix | After |
|---|---|---|---|
| [River](https://github.com/riverqueue/river/pull/1410) (Go, Postgres) | Two people retry one job. The second is told it is still cancelled | 1 of 10 trips | 0 of 10 |
| [Kombu](https://github.com/celery/kombu/pull/2873) (Python, used by Celery) | Two threads open a channel at once, and one is lost | 18 of 35 steps | 0 of 38 |

For River we ran the project's own SQL query against its own tables, not its Go code. Kombu is ready to run: [examples/kombu_default_channel.py](examples/kombu_default_channel.py).

## Add it to your project

**As a GitHub check.** Start your database as a service, then:

```yaml
- uses: pavansubbarao/data-systems-architect@main
  with:
    to: 127.0.0.1:5432
    setup: psql -h 127.0.0.1 -p $PORT -U postgres -f test/fresh.sql
    a: ./bin/take-one-job
    observe: psql -h 127.0.0.1 -p $PORT -U postgres -Atc 'select state, count(*) from jobs group by 1 order by 1'
    mode: pause,kill
```

Pin a commit in place of `main` if you want no surprises. The check fails on a bad outcome, and also when nothing was tested.

**In pytest.**

```python
from gap_test import check, interleave

def test_two_workers_cannot_both_take_the_job():
    check(interleave(setup, take_job, take_job, observe, trace=["myproject/queue.py"]))
```

**As a skill for Claude Code.**

```
git clone https://github.com/pavansubbarao/data-systems-architect ~/.claude/skills/data-systems-architect
```

For the Claude app, zip the folder and upload it as a skill, if your plan allows that. Other AI assistants can use it too: the skill is plain Markdown, so ask them to start from `SKILL.md`.

## What the skill adds

| You want to | Try asking |
|---|---|
| Grasp a big project | "Map this project and show me where two actions can collide" |
| Scale something | "Should we shard or cache this? Here is a day of traffic" |
| Hunt for timing bugs | "Find a race condition in this project and prove it" |
| Design something new | "Design an order system for 500 writes a second" |
| Review what you have | "Why did we lose data in this failover?" |
| Run a live system | "Plan this migration, with a way back for each step" |
| Pick or doubt a product | "What can Redis lose in a failover?" |
| Check popular advice | "Is it true that a lock with an expiry is safe?" |
| Learn or teach | "Teach me write skew with an example" |

Every finding must survive a list of questions that try to dismiss it, and it is labelled proven, partly proven or suspected.

## Limits, so you can trust the rest

- **An action nobody can see.** `survey.py` and `discover.py` find most writes you forgot. A write in another repository, in a trigger, or built at run time and never run stays hidden.
- **The map sees shapes.** On a made-up project of 210 modules it found all 115 planted faults and accused none of 95 safe look-alikes, but the same author wrote both. On four real projects, a fault that was already known was in the ledger each time, in the first fifth of the rows. Two of those rows stay after the fix: only a test sees behaviour. Links between functions are found by name and type, so some are missing and a few are wrong.
- **Memory tests go step by step.** Faults that need a processor to reorder memory still need Go's race detector, ThreadSanitizer, Loom or jcstress.
- **Not visible:** machines whose clocks disagree. No lead does not mean no bug.
- **It refuses what it cannot judge:** a program that fails alone, an outcome that changes by itself, or a server on another machine.
- **A lead is not a verdict.** Someone still has to say who is hurt.
- **How well does it find bugs by itself?** We tested it blind, with answers and scoring rules fixed beforehand. The same AI hunted for known bugs with and without the skill, one run each:

  | Test | With the skill | Without it |
  |---|---|---|
  | Early version, before the testers existed, 6 bugs | 2 | 2 |
  | Version with the testers, 4 fresh bugs | 3 | 2 |

  One bug more in one run could be luck. Both sides proved most of their findings by running the code. The AI wrote most of its own tests and never used the wire tester. So this does not show that the skill makes an AI better at finding bugs. What the testers do is make a failure easy to repeat, watch and keep as a test.
- Trying every timing is an established idea in testing research. This project makes it easy to use on ordinary programs.
- Linux, macOS or WSL. **Use a throwaway server only:** the setup command runs before every try.

## Inside

```
SKILL.md                 the catalog: which file to open for which task
scripts/                 project map, traffic arithmetic, wire, memory and Python testers, settings check,
                         replay page, labs
references/              seven facts, twelve principles, one guide per task,
                         11 product pages, 22 patterns, 14 real failures
examples/  tests/        bugs you can run, and tests for the tools
assets/workspace/        a blank seven-stage design workspace
action.yml               the reusable GitHub check
```

It follows ICM: folders and short files do the routing, so an assistant loads only what a task needs. After changing anything, run `python -m pytest`.

## Credits

The principles are original explanations of widely known ideas. They were shaped by *Designing Data-Intensive Applications* (Martin Kleppmann, and Chris Riccomini for the second edition) and by the chapter list of Ben Dicken's stream series on it. None of them is affiliated with this project. All sources: [references/sources.md](references/sources.md).

Built with Claude.

## Licence

[MIT](LICENSE). Use it at work, change it, ship it.
