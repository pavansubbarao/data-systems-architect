---
id: P07
topic: Transactions
facts: [F5, F3]
---

# P07: Together

**A transaction lets you pretend you are alone and that nothing breaks halfway. Know which part of that is real.**

## Why it must be so
Crashes can stop work in the middle, and other users can slip between your read and your write. Without help, every piece of code must handle every interleaving. A transaction moves that burden into the database.

Rests on: F5 (things overlap); F3 (parts fail, and silence is ambiguous).

## How it works
- Atomic: all of it or none of it, so a failed attempt can be retried. Durable: once confirmed, it survives a crash.
- Isolation is a dial. Read committed hides unfinished work. Snapshot isolation gives you one frozen view. Serializable behaves as if transactions ran one at a time.
- Lost update: two people read 10, each adds 1, and both write 11. Use an atomic update, a lock or a version check.
- Write skew: two people check the same rule and then change different rows, and together they break it. Snapshots do not stop this; serializable does.
- Snapshots work by keeping several versions of each row, so readers and writers do not block each other. Old versions must be cleaned up.

## Choose
| When | Then |
|---|---|
| A rule spans several rows | Serializable, with retries |
| Counter or balance | One atomic update statement plus a constraint |
| Long report | Snapshot on a replica |

## Ask
- Which rules must never be broken, even for a moment?
- What happens when two of these run at once?
- Is every transaction safe to retry?

## Warning signs
- Read in the app, decide, then write back, with no version check
- Network calls inside an open transaction
- Trusting an isolation level by its name: databases use the same names differently

## Prove it
- Run two copies in parallel thousands of times, then check the rule
- Crash between steps and look for half-finished work

## Seen in the wild
Test result: Jepsen ran MySQL 8.0.34 at Repeatable Read on one healthy server and still saw lost updates. The name of the level promised more than it gave. ([source](https://jepsen.io/analyses/mysql-8.0.34))

See it happen: `python scripts/labs.py lost-update`

## Check yourself
Q: Two admins each check 'is there another admin?' and then remove themselves, at the same moment. Who is left?

A: Nobody. Each saw the other in its snapshot. That is write skew. Use serializable, or lock a row that both must touch.
