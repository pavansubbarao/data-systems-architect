# Find mode

One job: find a real, unreported fault in an existing system and prove it. Expect most leads to die; that is the method working.

What makes this mode different: **you do not judge timing by eye. You run the real code and let `scripts/gap_test.py` try every gap.** Reading picks what to run; running decides.

Budget: this file, the header of `gap_test.py`, one principle file per lead.

## 1. Pick ground worth searching
- Prefer code where two processes write the same row: queues, schedulers, payments, stock, leases, sync.
- Read the project's contribution and AI rules first. Some ban scan-driven reports; some block accounts for duplicates. Obey them or choose another project.

## 2. Draw the state machine
List each stored state, every writer that changes it, and which process that writer runs in. Two writers in different processes on one state is where to look.

## 3. List the pairs, then run them
Make one table before reading for bugs. One row per stored state or shared object, one column per actor that touches it: user call, worker, retry, sweeper, timeout, shutdown, first-time setup.

Every pair of actors on one row is a test to run, **including an actor paired with itself**, and every actor is also a kill test. Do the boring pairs too: first use of a lazy connection looks harmless and was missed twice by reading.

```python
from gap_test import interleave, crash_retry, report
report(interleave(setup, a, b, observe, trace=["project/file.py"]))   # b runs inside every gap of a
report(crash_retry(setup, a, a, observe, trace=["project/file.py"]))  # a is killed in every gap, then redelivered
```

For asyncio code use `interleave_async`, and `cancel_async` for what a shutdown or timeout does to a task that is waiting. The file's header shows every option, with `ok=` for your own rule, `only=` to replay one gap, and `check()` for a test suite.

- First run `python scripts/gap_test.py`. It checks itself on this machine.
- Local, throwaway copy and database only. Never a live system.
- `observe` returns what a user would notice: copies queued, money moved, errors raised, connections open, what was safely saved when the call returned.
- Call the real functions. Fake only what is outside the project, and say what you faked.
- In a kill test, the calling code around the function counts: add the ack as its own line.
- Keep a ledger: pair, gaps tried, outcome. "0 gaps tried" is a failed test, not a pass. A pair you could not run is written as **not tested**, never as safe.

It cannot see: races inside one line or one database call, three-way races, or code that is not Python. For those, hold one side still by hand (a held lock, an uncommitted transaction) and mark them as hand-tested.

Use the seven shapes to choose which pairs go first:

| Shape | Ask | Fact | Principle |
|---|---|---|---|
| Read, decide, write with no lock or condition | what if it changes in between? | F5 | P07 |
| **Siblings that differ**: one path checks, its twin does not | why does only one need this? | F5 | P07 |
| Work done, then the reply or ack is lost | what if this runs twice? | F3 | P08 |
| A lease or lock expires while its holder still runs | what if this freezes here for 30 seconds? | F3, F4 | P08 |
| Two stores written one after the other | what if it dies between them? | F3 | P11, P12 |
| Locks taken in different orders | who waits for whom? | F5 | P07 |
| A scan that grows with history, run on a timer | what does it cost in a year? | F1, F2 | P03 |

The second shape has been the best producer: the authors already agree that the danger is real. List who calls a "must use" helper, then find the path that skips it.

## 4. Try to kill each lead
The tool reports odd outcomes, not bugs. Start with your own scenario: a lease that needs time to run out, or a baseline that is wrong, gives false leads.
Drop it if any answer is yes. Write down which one killed it.
1. **Is there a harmless order?** If the result equals some order in which the steps ran one at a time, it is not a bug.
2. **Does something else stop it?** A constraint, a condition in the write, a lock taken by the caller, a later repair job.
3. **Is it already fixed** on the newest main branch?
4. **Is it already reported or claimed?** Search issues and open pull requests by function name and by symptom. Search results can be weeks old, so check the code and the pull request itself.
5. **Would nobody notice?** Name who is hurt and how. If you cannot, stop.

## 5. Prove it
- Use the real database and the real functions. Hold one side still in the gap, let the other finish, then release it.
- Prefer a real lock wait to a patched function: it shows that the fix really makes one side wait.
- The test must fail on main **because of the bug**, and pass with the fix.
- **Confirm it a second way**, without the tool: a real `kill -9`, plain threads, or two real connections. Say how often it happens by itself, even if that is "0 of 3000".
- **Give the project's own recovery a chance.** Run its sweeper or retry several times with realistic settings before you call work lost.
- **Read the count.** "Exit 0" with everything skipped is not a pass. See the words "passed" and "failed" for your own tests.
- Run the same scenario on the fixed code. The lead must go away, and the count of gaps tried must not be zero.
- Label every finding **proven** (fails on real code), **partly proven** (something important was faked) or **suspected** (read only).
- If you cannot make it fail, report it as suspected or drop it. Never call it a bug.

## 6. Fix it the project's way
Use the project's own helper, error and lock order. The smallest change wins. Check that a new lock does not create a deadlock: take locks in the order the other writer takes them.

## 7. Report
Tell the maintainers before you tell the public, unless their rules say otherwise. Leave behind the regression test: `check(interleave(...))`.

Use the finding format, one per bug, and always list the leads that died and why.

```
### Finding: short name
- What happens: the harm, in the user's words
- Sequence: numbered steps, naming the process that does each
- Evidence: file and function, and the test that fails without the fix
- How likely: honest; say when the window is small
- Not checked: databases, versions or tests that were not run
```

Human check: the person can retell the sequence without notes. If not, it is not ready to send.

A security hole goes to the project's private security contact, never to a public issue.
