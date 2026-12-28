# Guard: one change, before it is merged

Use this when somebody has a branch, a diff or fresh code, and also when **you** have just written code that saves something. Ordinary tests run one thing at a time, so they stay green over these faults.

## Steps

1. **Ask what is new.** `python scripts/before_merge.py PROJECT` compares the work with the main branch. `--base REF` picks another point. It changes nothing and needs no running program.
2. **Read each question it adds.** Follow both code paths to the end, callers above included. Look for a unique rule, a lock higher up, or a second look at the row. If one covers it, say which line, and stop.
3. **Prove it.** Run the real code with `scripts/wire_test.py` and the mode it names, on a throwaway database. See [testers.md](testers.md). Run it one after the other first: that must be right, or the test means nothing.
4. **Fix the smallest thing**, then run both again. The question should be listed as closed and the test should pass.
5. **Leave the test behind**, with `--write-test`.

## What to tell the person

One line on what a customer would see, the two places in the code, what was run and what it gave. Keep three words apart: **asked** (the tool), **read** (you followed the code), **proven** (it was run and went wrong). Never call a question a bug.

## How far to trust it

- On 134 real commits from six large projects it spoke on 7. Those 7 were not all examined, so no rate of true findings is claimed.
- With two proven faults put back into a large real project it named both, and when they were fixed it said that they were closed.
- **Silence is not safety.** It sees code that talks to stored data. It does not see rules kept in a dashboard, another repository or somebody's head. `survey.py` writes what it could not see in `COVERAGE.md`.
- Expect 5 to 20 seconds on a few thousand files, and minutes on the largest. The second run is faster.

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
