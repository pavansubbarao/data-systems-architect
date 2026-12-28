# Review mode

One job: find where a real system can break its promise, and rank the findings.

1. **Collect.** Diagram or description, top queries, load numbers, last three incidents. Ask only for what is missing. Read the real settings with `scripts/db_check.py` where you may; do not assume defaults. Then read the page of each product in [platforms](platforms/index.md).
2. **Draw the data's path.** For one important write: where it is accepted, when the user is told "done", and every place it is copied to afterwards. Most findings live on this line.
3. **Walk the seven facts along that path.** At each hop ask:
   - F1: how far does this travel, and how many times per request?
   - F2: what fills up first?
   - F3: what if this reply never comes?
   - F4: who else believes something different right now?
   - F5: what if two of these run at once?
   - F6: what if the other side runs last week's code?
   - F7: who is hurt if this is wrong or leaked?
4. **Open only the principle files the answers point to.** Use their Warning signs as a checklist.
5. **Report.** Order by harm, then likelihood. For each finding: what happens, the exact sequence that triggers it, the evidence (file, setting, query), the smallest fix, and the test that proves the fix. Separate **confirmed** from **suspected**.

Human check: the person confirms the data path in step 2 before any findings are written. A wrong path makes every finding wrong.

Do not recommend a rewrite when a constraint, an index, an idempotency key or a rehearsed failover solves it.
