# Whole project mode

One job: read a project of any size and end with a list of collisions that is complete **as far as the tool can see**, and honest about where it cannot.

Nobody can hold 300 modules in mind, and no model should try. A script reads everything; you read one page at a time. The pages form a small library in the project, a second brain for its data: one catalog, one page per module, one page per stored thing, one ledger.

```
pip install -r scripts/requirements.txt
python scripts/survey.py map PROJECT
```

It parses the code with tree-sitter, follows calls from where work starts (a request, a message, a timer) to where data changes, and gives each careless write one row. Mapping 118 modules takes about 10 seconds, 254 modules about 30. Later runs read only what changed and keep your marks.

## The workspace it builds
`.data-brain/` in the project is an ICM workspace of its own. `_map/` is generated and never edited. Five folders hold the work, each with a contract that names its inputs, its output and one human check:

| Stage | Done when |
|---|---|
| `_map/` | read DESIGN.md (layers, circles, owners, copies), then **COVERAGE.md**. Tables that are defined but that nobody is seen writing mean a layer the script does not understand. Find it and read it by hand |
| `01_read/` | every function that touches data has been read and has a note. `survey.py read` prints the next unread code; `survey.py note` records it. Changed code becomes unread again |
| `02_rules/` | about ten rules that must never be wrong, each with the line that decides it |
| `03_test/` | every strong row is marked, with what was run |
| `04_report/` | proven, not tested, not visible |

`survey.py status PROJECT` says where you are, `survey.py check PROJECT` says what is missing or no longer points at real code. Start there in each session, and do not stop at a sample: the count of unread functions is the honest answer to "do we understand it?"

For one request from its first line to its last change: `survey.py show PROJECT <function>`. For how rows change state: `_map/states.md`. If the `pair-coder` skill is present, its `.pair/_repo/` pages answer how the code is built, and its runs are the place to fix what you find. Link to them; do not copy.

## Think, then test
A row is a question, not a fault. The script knows shapes; you know meaning.
1. Take rows that can break one of the rules, whatever their score. `survey.py next` gives the strongest, one per thing.
2. **Bet first**: `survey.py bet PROJECT G12 70`. `status` later tells you whether you see ghosts.
3. Kill or prove it with steps 4 and 5 of [find.md](find.md). Prefer the real code. If you can only replay its statements, label it *partly proven*.
4. `survey.py mark PROJECT G12 clean|bug|dead|blocked "what was run"`.
5. After a bug, `survey.py like PROJECT G12` lists its relatives. Look for the one change that makes the whole family impossible.

## Rows
| Row | Means | Test |
|---|---|---|
| `thing: A against B` | A writes without a lock or a condition; B is the worst partner found | pause |
| several writes, no transaction | a crash in between leaves half | kill |
| two stores, one after the other | saved here, never sent there | kill |
| a copy nobody refreshes | a cache is made from this thing, and this writer leaves it old | pause, with `--also` |
| copy cleared before the change is visible | a reader refills it with the old value before the commit | pause, with `--also` |
| marked done before it is done | the proof is saved first; the work fails; the retry sees the proof and stops | kill, then run again |
| locks, but never looks again | the check came before the lock; whoever waited does it a second time | pause, on the call that checks |
| a message can arrive twice | adds a row, no sign of a check for repeats | lost |
| outside call inside a transaction | locks held while a stranger thinks; charged, then rolled back | lost |

Score 5 and more: test. 2 to 4: read the store page first. Less: only when the thing is on your list of rules.

## Big projects
- Work in slices: `next --module billing`. One thing at a time, all its writers, across all modules.
- Several people or agents: split by stored thing, never by module. Collisions live between modules.
- Finish a slice with the words *tested*, *not tested* and *not visible*. Never "the project is safe".

## How good is it
On a made-up project of 210 modules in seven languages with 115 planted faults and 95 safe look-alikes, it listed all 115 and accused none of the 95. The same person wrote both, so read this as "it does what it was built for", not as a promise. On four real projects with a fault that was already known, the fault was in the ledger each time: rows 2 of 35, 13 of 274, 22 of 137 and 28 of 138. Two of these rows stay after the fix, because the script sees shapes and only a test sees behaviour. It never sees triggers, code in other repositories, table names built at run time, or parsers it does not have. `discover.py --run` watches real traffic and catches part of that.

Human check: the person agrees with the list of rules. A collision is only a fault if it breaks one of them.
