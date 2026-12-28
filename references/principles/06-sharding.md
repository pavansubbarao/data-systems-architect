---
id: P06
topic: Partitioning (sharding)
facts: [F2, F1]
---

# P06: Split

**Split data so that load spreads evenly and related data stays together. Those two goals fight.**

## Why it must be so
When one machine cannot hold the data or the writes, each row needs one home among many. The rule that picks the home decides everything: which queries touch one shard and which must ask them all.

Rests on: F2 (one machine is finite); F1 (distance costs time).

## How it works
- Range by key keeps neighbours together, so scans are cheap. But today's timestamps all land on one hot shard.
- Hash by key spreads load well, but destroys order, so range scans ask everyone.
- A combined key does both: hash the customer to choose the shard, then sort by time inside it.
- Hashing cannot split one famous key. Give that key several sub-keys and gather them on read.
- Use many small partitions and move whole ones when servers are added. Hash modulo the server count moves nearly everything.

## Choose
| When | Then |
|---|---|
| One machine still fits | Do not shard. Use a bigger machine, read replicas or archiving first |
| Many customers, each small | Shard by customer ID |
| Time-ordered data | Combined key: source first, then time |

## Ask
- Which column appears in almost every query?
- How big is the largest single key?
- How do we add a server while running?

## Warning signs
- Sharding by date for a write-heavy table
- Most queries touch every shard
- A shard key that changes during a row's life

## Prove it
- Replay real keys through the rule and compare the fullest shard with the average
- List the top queries and count the shards each one touches

## Seen in the wild
What changed: Kleppmann says machines have grown, so most workloads now fit on one. Copies for safety still matter at every size, while splitting data has become a specialist need. ([source](https://newsletter.pragmaticengineer.com/p/designing-data-intensive-applications))

See it happen: `python scripts/labs.py move`

## Check yourself
Q: You shard sensor data by day across 30 servers. How many of them handle today's writes?

A: One. The other 29 are idle for writes. Put the sensor ID ahead of the time in the key.
