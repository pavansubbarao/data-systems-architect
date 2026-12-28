---
id: P05
topic: Replication
facts: [F3, F1, F4]
---

# P05: Copies

**Copies buy survival and nearby reads. The price is that copies disagree for a while.**

## Why it must be so
If one machine holds the only copy, its failure is your failure. So you keep several. But news takes time to travel, so either the writer waits for the copies or readers may see the past.

Rests on: F3 (parts fail, and silence is ambiguous); F1 (distance costs time); F4 (there is no shared now).

## How it works
- Single leader: all writes go to one node and followers replay its log. Simple, and the usual default.
- Synchronous copying waits for a follower, so an acknowledged write survives losing the leader. Asynchronous is faster but can lose the last writes.
- Replication lag shows up as odd behaviour: my own post is missing, or time runs backwards between two refreshes. Fix it with read-your-writes and monotonic reads.
- Multi-leader accepts writes in many places, so conflicts are certain and you must define how they merge.
- Leaderless uses overlap: with n copies, waiting for w writes and r reads where w + r > n makes the two groups share a node. That helps freshness but is not a full guarantee.

## Choose
| When | Then |
|---|---|
| Most applications | One leader, one synchronous standby, more asynchronous readers |
| Users write from several regions or offline | Multi-leader, with conflict rules designed first |
| Always accept writes, tolerate staleness | Leaderless with tuned quorums |

## Ask
- How many seconds of acknowledged writes may we lose?
- Who decides that the leader is dead, and how is the old one stopped?
- Which reads must be fresh?

## Warning signs
- Failover that has never been rehearsed
- Reading from a replica right after writing to the leader
- 'Last write wins' on data you cannot afford to lose

## Prove it
- Kill the leader under write load and count the acknowledged writes that are missing
- Add 10 seconds of lag and use the product

## Seen in the wild
Incident: GitHub lost contact between two sites for 43 seconds. Failover worked, but each side now held writes the other lacked, and service stayed degraded for just over 24 hours. ([source](https://github.blog/news-insights/company-news/oct21-post-incident-analysis/))

## Check yourself
Q: The leader confirms a write, then dies before any follower copies it. Is the write safe?

A: Not with asynchronous replication: the new leader never heard of it. If that loss is unacceptable, confirm only after a second copy exists.
