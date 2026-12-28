# Whole project mode

One job: read a project of any size and end with a list of collisions that is complete **as far as the tool can see**, and honest about where it cannot.

Nobody can hold 300 modules in mind, and no model should try. A script reads everything; you read one page at a time. The pages form a small library in the project, a second brain for its data: one catalog, one page per module, one page per stored thing, one ledger.

```
pip install -r scripts/requirements.txt
python scripts/survey.py map PROJECT
```

It parses the code with tree-sitter, follows calls from where work starts (a request, a message, a timer) to where data changes, and gives each careless write one row. Mapping 118 modules takes about 6 seconds, 254 modules 11. Later runs read only what changed and keep your marks.

## Walk down, stop early
1. `.data-brain/CLAUDE.md`: the catalog. `INDEX.md`: modules, and things that several modules write.
2. **`COVERAGE.md` before anything else you conclude.** Tables that are defined but that nobody is seen writing mean a layer the tool does not understand. If they are a large part, find that layer, read it by hand, and say so in the report.
3. `stores/<thing>.md`: everyone who changes one thing, with the statement and the line. This is the page that matters.
4. Open source only at the lines a page names.

If the `pair-coder` skill is present, its `.pair/_repo/` pages answer how the code is built, and its runs are the place to fix what you find. Link to them; do not copy.

## Think, then test
A row is a question, not a fault. The script knows shapes; you know meaning.
1. **Name the rule for each important thing** (step 3 of [think.md](think.md)): stock is never below zero, a closed group stays closed, one job has one owner. Ten rules cover most projects. Write them in `.data-brain/rules.md`, with the place that decides each one.
2. Read the store page of each. Which writers can break the rule? The script does not know that a clean-up is harmless, or that a tiny admin page can undo a lock.
3. `survey.py next PROJECT` gives the strongest rows that nobody has tested, one per thing, with the path and the statement.
4. Kill or prove each one with steps 4 and 5 of [find.md](find.md). Prefer the real code. If you can only replay its statements, label it *partly proven*.
5. `survey.py mark PROJECT G12 clean|bug|dead|blocked "what was run"`. The next session starts where you stopped.

## Rows
| Row | Means | Test |
|---|---|---|
| `thing: A against B` | A writes without a lock or a condition; B is the worst partner found | pause |
| several writes, no transaction | a crash in between leaves half | kill |
| two stores, one after the other | saved here, never sent there | kill |
| a message can arrive twice | adds a row, no sign of a check for repeats | lost |
| outside call inside a transaction | locks held while a stranger thinks; charged, then rolled back | lost |

Score 5 and more: test. 2 to 4: read the store page first. Less: only when the thing is on your list of rules.

## Big projects
- Work in slices: `next --module billing`. One thing at a time, all its writers, across all modules.
- Several people or agents: split by stored thing, never by module. Collisions live between modules.
- Finish a slice with the words *tested*, *not tested* and *not visible*. Never "the project is safe".

## How good is it
On a made-up project of 210 modules in seven languages with 115 planted faults and 95 safe look-alikes, it listed all 115 and accused none of the 95. The same person wrote both, so read this as "it does what it was built for", not as a promise. On four real projects with a fault that was already known, the fault was in the ledger each time: rows 2 of 35, 13 of 228, 22 of 137 and 27 of 159. Two of these rows stay after the fix, because the script sees shapes and only a test sees behaviour. It never sees triggers, code in other repositories, table names built at run time, or parsers it does not have. `discover.py --run` watches real traffic and catches part of that.

Human check: the person agrees with the list of rules. A collision is only a fault if it breaks one of them.
