# Patterns

One job: pick a known shape, and know how it breaks. A pattern is an answer; make sure that you have its question. The first row beats all others when it is possible.

| Pattern | Use when | How | How it breaks | Fact | Prove it |
|---|---|---|---|---|---|
| **One place decides** | A rule must never break | Put the rule in one row, one constraint or one partition. Everything below is second best | The rule spans two stores; then nothing decides | F5 | Run every pair of writers: `wire_test.py --plan` |
| **Condition in the write** | Read, decide, write | `UPDATE ... WHERE state = 'new'`, then check that one row changed | Nobody checks the row count | F5 | pause |
| **Idempotency key** | The caller may retry | Store the key and the result in the same transaction as the work | Key saved before or after the work, not with it; a new key per attempt | F3 | lost |
| **Transactional outbox** | Save here and tell others | Write the event in the same transaction; a relay sends it | Relay sends twice (receivers must dedupe); table never cleaned | F3 | kill |
| **Inbox** | A message can arrive twice | Insert the message ID and do the work in one transaction | ID in Redis, work in SQL | F3 | lost |
| **Lease and fencing token** | One worker at a time | A number that grows with each lease; the store refuses older ones | The holder trusts its own clock | F4 | pause past the limit |
| **Saga** | Steps in systems that cannot share a transaction | Each step has an undo; the state is stored before each step | No undo for emails; undo runs before the step it undoes | F3 | kill after each step |
| **Expand and contract** | Change a schema while running | Add, write both, backfill, compare, move readers, remove | Dropping before the last old reader is gone | F6 | Run last week's code on the new schema |
| **Change data capture** | Keep copies in step | Read the database's own log | Slot fills the disk; a schema change stops it; deletes are ignored | F4 | Stop the reader for a day |
| **Cache-aside with one loader** | Same slow read, often | On a miss one caller loads, the others wait; expiry with jitter | Stampede on expiry; delete and reload cross, and the old value stays | F1 F5 | Expire a hot key under load |
| **Read your own write** | Replicas lag | Read from the primary for a while, or wait for a position | All reads fall back to the primary at once when lag grows | F4 | Pause a replica |
| **Retry with a budget** | Short failures | Backoff, jitter, a cap on the share of retries, only at one layer | Every layer retries: 3 x 3 x 3 | F2 F3 | Cut the network for 10 seconds |
| **Load shedding and backpressure** | More work than you can do | Bounded queues; refuse early; drop what nobody waits for | An endless queue hides the problem until nothing is fresh | F2 | Twice the expected load |
| **Circuit breaker** | A dependency is down | Stop calling, answer in a simpler way, try one call later | It opens for one bad shard and cuts off all | F3 | Slow the dependency; do not only kill it |
| **Bulkhead** | One tenant or feature eats everything | Own pools and limits for each | Shared database behind separate pools | F2 | Flood one tenant |
| **Cells** | Limit how much one failure takes down | Whole small copies of the system; route by customer | A shared control plane | F2 F3 | Lose one cell |
| **Event sourcing** | The history is the product | Keep events, build the state from them | Events shaped like last year's screens; no way to erase a person | F6 F7 | Rebuild from zero and time it |
| **Separate read model** | Reads and writes need other shapes | Build views from the log | Nobody can rebuild the view | F1 | Delete the view and rebuild |
| **Claim check** | Big payloads in messages | Store the file, send its address | File deleted before the last reader | F2 | Replay an old message |
| **Reconciliation** | Two stores must agree | Compare on a schedule, name a winner, repair | It hides a race for years; it also races with live writes | F3 | Damage a row, wait |
| **Tombstone** | Delete across copies | A marker with a version that outlives every slow copy | Marker removed too early: data returns | F4 F7 | Bring back a copy that was away |
| **Dead letter queue** | Poison messages | Park after a few tries, alert, replay by hand | Nobody looks | F3 | Send garbage |

Two patterns that both guard the same rule are one too many: say which one decides.
