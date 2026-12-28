---
id: P09
topic: Consistency and consensus
facts: [F4, F3, F1]
---

# P09: Agreement

**Agreement needs a majority and a round trip. Spend it only where disagreement would do damage.**

## Why it must be so
With no shared now, nodes agree only by talking. Any two majorities share at least one member, so two conflicting decisions cannot both win. The cost is waiting, and stopping when no majority can be reached.

Rests on: F4 (there is no shared now); F3 (parts fail, and silence is ambiguous); F1 (distance costs time).

## How it works
- Linearizable means the system acts as if there were one copy: once anyone has seen the new value, nobody sees the old one.
- That costs a network trip, even on good days. In a network split, the cut-off side must refuse to answer or risk being wrong.
- Causal order is cheaper: effects never appear before their causes. It is enough for most human-facing features.
- Consensus, leader election, uniqueness and an ordered log are the same problem in different clothes. Solve it with a proven system.
- Two-phase commit is different: everyone must say yes, and if the coordinator dies at the wrong moment the others are stuck holding locks.

## Choose
| When | Then |
|---|---|
| Unique names, leader election, locks | A consensus system: etcd, ZooKeeper, or a database with one leader |
| Feeds, comments, counts | Causal or eventual consistency |
| One action across two services | Saga or outbox with idempotent steps, in place of two-phase commit |

## Ask
- What exactly goes wrong if two nodes disagree here?
- What should the minority side do in a split?
- Can this rule live inside one shard?

## Warning signs
- Home-made leader election
- An even number of voters
- Strong consistency everywhere because it 'feels safer'

## Prove it
- Split the network and check that only one side accepts writes
- Run a linearizability checker, such as Jepsen's, on the critical path

## Seen in the wild
What changed: Amazon S3 can now refuse a write if the object exists or has changed. The first writer wins and the rest get an error, so many designs no longer need a separate lock service. ([source](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html))

## Check yourself
Q: Why five voters and not four?

A: Four needs three votes, so it survives one failure, the same as three voters. Five needs three and survives two. The even extra adds cost and no safety.
