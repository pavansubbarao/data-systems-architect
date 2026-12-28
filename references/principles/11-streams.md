---
id: P11
topic: Stream processing
facts: [F4, F3, F6]
---

# P11: Streams

**Current state is the sum of past events. Keep the events and you can rebuild any view.**

## Why it must be so
Most data never ends; it keeps arriving. Tables show the result and the log shows how it got there. Keep the ordered log and each consumer can go at its own pace, catch up after a crash, or start again from zero.

Rests on: F4 (there is no shared now); F3 (parts fail, and silence is ambiguous); F6 (everything changes).

## How it works
- A log-based broker appends events and remembers each reader's position. Reading deletes nothing, so readers do not disturb each other.
- Order holds within a partition only. Put events that must stay in order under the same key.
- Change data capture turns the database's own log into a stream, so other systems follow without dual writes.
- Event time is when it happened; processing time is when you saw it. Late events are normal, so decide how long a window waits and what happens after.
- Delivery is usually at least once. Correct results come from saving output and position together, or from writes that are safe to repeat.

## Choose
| When | Then |
|---|---|
| Tasks handed to workers, order unimportant | Queue such as RabbitMQ or SQS |
| Many readers, replay, ordering | Log such as Kafka |
| Keep search or a cache in step with the database | Change data capture |

## Ask
- What must stay in order, and by which key?
- How late can an event be?
- Can we rebuild this view from the log?

## Warning signs
- Writing to the database and the broker in two separate steps
- Windows based on arrival time
- No alert on consumer lag

## Prove it
- Replay the log into an empty store and compare with the live one
- Stop a consumer for an hour and time its recovery
- Deliver every event twice

## Seen in the wild
Useful trick: Reading a log does not disturb it. So run the old and new consumer side by side, compare their answers, then switch. ([source](https://gotopia.tech/articles/284))

See it happen: `python scripts/labs.py twice`

## Check yourself
Q: Your service saves an order, then publishes 'order placed', and crashes in between. What now?

A: The order exists but nobody hears about it. Save the event in the same transaction (an outbox) or read it from the database log, then publish from there.
