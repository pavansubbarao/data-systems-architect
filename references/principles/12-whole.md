---
id: P12
topic: The future of data systems
facts: [F7, F6, F3, F4]
---

# P12: Whole

**Name one source of truth. Everything else is a view you can throw away and rebuild.**

## Why it must be so
No single tool does everything, so real systems keep the same data in many forms. They stay honest only if one place decides the order of changes and every other copy follows it.

Rests on: F7 (data stands for people); F6 (everything changes); F3 (parts fail, and silence is ambiguous); F4 (there is no shared now).

## How it works
- Label each store: system of record or derived. Caches, search indexes, dashboards and recommendations are all derived.
- Send changes one way through one ordered path. Two independent writers will sooner or later disagree for good.
- Move work between write time and read time. An index, a cache and a materialised view are the same idea at different points on that line.
- Correctness is end to end. Carry one request ID from the user's click to the final write, because no single layer can remove every duplicate.
- Check, do not hope: compare copies, test restores, audit totals.
- Collect less, delete on purpose, and be able to explain any automated decision to the person it affects.

## Choose
| When | Then |
|---|---|
| New read pattern | Add a derived view and leave the source alone |
| Changing the schema of a view | Build the new view beside the old one, compare, then switch |
| Sensitive data with no clear use | Do not collect it |

## Ask
- If these two stores disagree, which one wins?
- Can we delete this view today and rebuild it?
- Who could be harmed if this is wrong or leaked?

## Warning signs
- Nobody can say which copy is right
- Backups never restored
- Data kept 'in case it is useful'

## Prove it
- Delete a derived store and rebuild it
- Restore a backup and time it
- Reconcile source and views every day

## Seen in the wild
Incident: GitLab deleted its live database by mistake. The backup job had been failing and its alert emails were rejected, so nobody knew. A six-hour-old copy saved the rest. ([source](https://about.gitlab.com/blog/2017/02/10/postmortem-of-database-outage-of-january-31/))

See it happen: `python scripts/labs.py restore`

## Check yourself
Q: The app writes to the database and then to the cache. Two requests race. Can they disagree forever?

A: Yes. The database may apply A then B while the cache applies B then A. Nothing ever corrects it. Let the cache follow the database's log.
