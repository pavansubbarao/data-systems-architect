---
id: P08
topic: The trouble with distributed systems
facts: [F3, F4]
---

# P08: Doubt

**Silence tells you nothing. Build so that being wrong about it is harmless.**

## Why it must be so
On one computer things mostly work or crash. Across a network, part of the system fails while the rest carries on, and you cannot see which. Certainty is not available, so safety has to come from the design.

Rests on: F3 (parts fail, and silence is ambiguous); F4 (there is no shared now).

## How it works
- A timeout is a guess. Too short declares healthy nodes dead; too long keeps users waiting.
- After a timeout the work may or may not have happened. Retry with an idempotency key, so that doing it twice equals doing it once.
- Wall clocks jump and drift. Use them for display, monotonic clocks for durations, and counters or logs for order.
- A process can pause for seconds and wake up believing it still holds a lock. Give each lock a rising number and make storage refuse older ones (fencing).
- A node cannot trust its own opinion of itself. The majority decides.

## Choose
| When | Then |
|---|---|
| A call that changes something | Idempotency key, timeout, retries with backoff and jitter |
| Exclusive access | A lease plus a fencing token checked by the resource |
| Ordering events | A sequence from one owner, never timestamps from many machines |

## Ask
- If this reply never arrives, what do we do?
- What if this runs twice, or late?
- What if this process freezes for 30 seconds right here?

## Warning signs
- Retry loops with no limit or jitter
- Newest timestamp wins across machines
- A lock with an expiry and no fencing

## Prove it
- Drop, delay and duplicate messages in tests
- Pause a lock holder past its lease, then resume it

## Seen in the wild
Author's analysis: A client can freeze, lose its lock without knowing, wake up and write. No expiry time fixes that. Storage must refuse the older token. ([source](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html))

See it happen: `python scripts/labs.py fencing`

## Check yourself
Q: A payment call times out. Should you retry?

A: Yes, but only with the same idempotency key. The first attempt may have succeeded, and the key lets the server return the old result without charging again.
