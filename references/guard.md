# Guard: one change, before it is merged

Use this when somebody has a branch, a diff or fresh code, and also when **you** have just written code that saves something. Ordinary tests run one thing at a time, so they stay green over these faults.

## Steps

1. **Run it.** `python scripts/before_merge.py PROJECT` compares the work with the main branch. `--base REF` picks another point. It changes nothing and needs no running program.
2. **Read the brief. This is the main step.** It names each changed function that saves data, who else saves the same thing, what protects it, and what to ask. Open every one, with its callers and what it calls. Answer each question with a file and a line, not from memory.
3. **For each function, settle five things:**
   - What was read before the save, and is it read again after any lock? Values passed in by a caller are old.
   - Two at once: what does the second one see and do?
   - Stopped halfway, then run again: what is left, and what is done twice?
   - Which unique rule or condition in the database would stop a wrong result?
   - Does another place save the same thing more carefully? Why not this one?
4. **Look at the alerts** in the same way. A lock higher up, or a condition inside the update, may already cover it.
5. **Prove what is left.** `python scripts/prove.py new PROJECT path:line` writes the test, with the line from the alert. Fill its blanks and run it: [prove.md](prove.md). One after the other must be right first, or the test means nothing.
6. **Fix the smallest thing**, then `prove.py rerun`. Commit the proof folder: the check then knows this question is answered, until that code changes.

If the brief says that it cannot tell which table, find out: that is where the tool is blind and you are not.

## What to tell the person

One line on what a customer would see, the two places in the code, what was run and what it gave. Keep three words apart: **asked** (the tool), **read** (you followed the code), **proven** (it was run and went wrong). Never call a question a bug.

## How far to trust it

Measured by undoing real fixes for races in open source projects, picked by title before any run:

| 33 fixes, 5 projects it was not tuned on | Result |
|---|---|
| an alert fired | 3 |
| the brief showed changed code from the fix | 22 |
| neither the code nor an alert | 11 |

- On 56 ordinary commits no alert fired, and the brief was empty on 38.
- Nine shapes raise an alert: a lost change, a lock with no second look, half saved, saved but not sent, marked done too early, a repeated message, a forgotten copy, a copy cleared too early, an outside call inside a transaction.
- **So no alert means almost nothing.** The brief puts the right code in front of a reader. The reader finds the fault. How often a reader does was not measured.
- An empty brief on a change that you know saves data means the tool did not recognise it. Say so, and read the change yourself.
- Expect 5 to 20 seconds on a few thousand files, and minutes on the largest.

## Every pull request

```
- uses: actions/checkout@v4
  with: {fetch-depth: 0}
- run: |
    git clone -q --depth 1 https://github.com/pavansubbarao/data-systems-architect /tmp/dsa
    pip install -q -r /tmp/dsa/scripts/requirements.txt
    python3 /tmp/dsa/scripts/before_merge.py . --base "origin/${{ github.base_ref }}"
  continue-on-error: true
```

Keep `continue-on-error` until the team trusts it. A check that blocks people over a question gets switched off.
