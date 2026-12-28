# Data Systems Architect

[![test](https://github.com/pavansubbarao/data-systems-architect/actions/workflows/test.yml/badge.svg)](https://github.com/pavansubbarao/data-systems-architect/actions/workflows/test.yml)

**Find the bugs that only appear when two things happen at once, or when something dies halfway. In any language.**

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

## Test a running app, and every pair of actions

`--service "node server.js"` starts your real server and overlaps two requests inside it. It also shows races in the server's own memory, such as a coupon used twice. Try [examples/webapp](examples/webapp).

`--plan actions.json` takes a list of actions and tests **every pair**. In [examples/shop_plan.json](examples/shop_plan.json) it finds that selling while restocking also loses stock, which is easy to forget.

`examples/languages/try_all.sh` runs the same bug in JavaScript, Go, Rust, Java, Ruby, PHP and Bash.

For Python there is also `scripts/gap_test.py`. It works line by line, or with `fine=True` inside a line, so it can see races in memory. It covers threads, asyncio, a third worker and killed processes, and `show(...)` writes the same replay page.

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
| Hunt for timing bugs | "Find a race condition in this project and prove it" |
| Design something new | "Design an order system for 500 writes a second" |
| Review what you have | "Why did we lose data in this failover?" |
| Run a live system | "Plan this migration, with a way back for each step" |
| Check popular advice | "Is it true that a lock with an expiry is safe?" |
| Learn or teach | "Teach me write skew with an example" |

Every finding must survive a list of questions that try to dismiss it, and it is labelled proven, partly proven or suspected.

## Limits, so you can trust the rest

- **You list the actions.** The plan mode tries every pair, but it cannot know about an action you left out.
- **Not visible:** a race inside one database call, or machines whose clocks disagree. No lead does not mean no bug.
- **Memory races between two waits** need the language's own tool, such as Go's race detector, Loom for Rust or jcstress for Java. For Python, `gap_test.py` is included.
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
scripts/                 wire tester, gap tester, replay page, eight small labs, self-checks
references/              seven facts, twelve principles, one guide per task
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
