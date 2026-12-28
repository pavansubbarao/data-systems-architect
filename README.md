# Data Systems Architect

A skill for Claude that helps you design, review, test and run data systems. It starts from seven basic facts, and it asks for proof.

![Thirty-five pauses in real code: eighteen go wrong before the fix. Thirty-eight pauses after it: none do.](docs/every-pause.png)

## What makes it different

Most AI code reviews read your code and guess where timing could go wrong. This skill also **runs** the code. Its gap tester pauses one worker at every line, lets a second worker in, and checks the result. It can also kill the first worker at each line, to find work that is lost or done twice.

The gap tester is one Python file with no dependencies, so you can also use it without Claude:

| Question | Call |
|---|---|
| Two threads overlap. Is the result still right? | `interleave` |
| The process is killed halfway. Is work lost or done twice? | `crash_retry` |
| Two asyncio tasks overlap. | `interleave_async` |
| A shutdown or timeout cancels a waiting task. | `cancel_async` |

Checking many timings is an established testing idea. What this skill adds is joining it to a reading method, a list of questions that kill weak leads, and a clear label on every finding: proven, partly proven or suspected.

## A real example

This is from Kombu, the messaging library that Celery uses:

```python
if self._default_channel is None:
    self._default_channel = self.channel()
return self._default_channel
```

Two AI reviews read this code and missed the bug. One of them used an early version of this skill. If two threads arrive together, both see `None`, both open a channel, and one channel is lost.

| Version | Pauses tried | Wrong results |
|---|---|---|
| Before Kombu's fix | 35 | **18** |
| After Kombu's fix | 38 | **0** |

Run it yourself: [examples/kombu_default_channel.py](examples/kombu_default_channel.py)

## Put it in your test suite

```python
from gap_test import check, interleave

def test_two_workers_cannot_both_take_the_job():
    check(interleave(setup, take_job, take_job, observe, trace=["myproject/queue.py"]))
```

`check` fails with a readable report, and it also fails when nothing was tested. Every lead has a number. Pass `only=17` to replay that one gap in a debugger.

## Where it helps

| You want to | Try asking |
|---|---|
| Design something new | "Design an order system for 500 writes a second" |
| Review what you have | "Why did we lose data in this failover?" |
| Hunt for timing bugs | "Find a race condition in this project and prove it" |
| Run a live system | "Plan this migration, with a way back for each step" |
| Check popular advice | "Is it true that a lock with an expiry is safe?" |
| Learn or teach | "Teach me write skew with an example" |

## Install

For Claude Code:

```
git clone https://github.com/pavansubbarao/data-systems-architect ~/.claude/skills/data-systems-architect
```

For the Claude app, zip this folder and upload it as a skill, if your plan allows that.

## Try it without Claude

Everything in `scripts/` needs only Python 3.

```
python examples/async_shutdown.py     # an asyncio worker, cancelled at every wait
python scripts/gap_test.py            # checks that the gap tester works on your machine
python scripts/labs.py                # lists eight small experiments
python scripts/labs.py retry-storm    # the network heals, the system does not
```

The labs are simplified models, except `lost-update` and `restore`, which use a real SQLite database.

## What it cannot do yet

- The gap tester runs **Python only**. It does not cover races inside a single line or three workers at once.
- The kill test needs Linux, macOS or WSL.
- It caught 5 of 6 known bugs. The person running it knew where to point it, so this shows that it can expose a bug. It does not show that it finds every bug alone.
- In a separate blind test, an earlier version found no more known bugs than Claude did without the skill (2 of 6 each). That is why the gap tester exists. It has not had its own blind test yet.
- Use it on a local copy with throwaway data, never on a live system.

## How it is organised

It follows ICM: folders and short files do the routing, so only what a task needs is loaded.

```
SKILL.md                 the catalog: which file to open for which task
references/              seven facts, twelve principles, one guide per task
scripts/                 gap tester, labs, self-check
tests/                   tests for the tools
assets/workspace/        a blank seven-stage design workspace
examples/                the Kombu bug and an async shutdown, ready to run
```

After changing anything, run `python -m pytest`.

## Credits

The principles are original explanations of widely known ideas. They were shaped by *Designing Data-Intensive Applications* (Martin Kleppmann, and Chris Riccomini for the second edition) and by the chapter list of Ben Dicken's stream series on it. Neither is affiliated with this project. All sources: [references/sources.md](references/sources.md).

Built with Claude.
