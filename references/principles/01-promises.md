---
id: P01
topic: Reliable, scalable, maintainable
facts: [F2, F3, F6]
---

# P01: Promises

**A system is a promise with numbers on it. Write the numbers before you draw a box.**

## Why it must be so
Machines are finite and parts fail, so 'fast' and 'reliable' mean nothing until you say how fast, for whom, under what load, and with which parts broken. Only then can a design be judged right or wrong.

Rests on: F2 (one machine is finite); F3 (parts fail, and silence is ambiguous); F6 (everything changes).

## How it works
- Reliable means the user still gets the promised result when a part breaks. Design so that a fault in one part does not become a failure of the whole.
- Describe load with the few numbers that hurt: writes per second, reads per write, item size, largest customer, fan-out per request.
- Judge speed by percentiles. p50 is the typical request. p99 is the slowest 1 in 100, often your heaviest users.
- One page that waits on many calls is as slow as its slowest call, so rare slowness becomes common.
- Maintainable means easy to run, easy to understand and easy to change. Most of a system's cost arrives after launch.

## Choose
| When | Then |
|---|---|
| Load fits one machine with room to grow | Stay on one machine and keep a standby |
| p50 is fine, p99 is bad | Look for queues, locks, cold caches and huge customers before adding servers |
| Nobody can state the target | Stop designing and agree the numbers first |

## Ask
- What does the user see when this part is down?
- Which load number doubles first, and what breaks when it does?
- What are the p50 and p99 targets, measured where?

## Warning signs
- Averages on the dashboard, no percentiles
- 'It should scale' with no number attached
- A load test that waits for each reply before sending the next request

## Prove it
- Load test at 2x the expected peak and record p50, p95 and p99
- Kill one component under load and check that the promise still holds

## Seen in the wild
Research: A small service ran well at 280 requests a second. A 10-second network outage pushed it into an overload it could not leave by itself. Being near the limit was the hidden risk. ([source](https://sigops.org/s/conferences/hotos/2021/papers/hotos21-s11-bronson.pdf))

See it happen: `python scripts/labs.py tail`

## Check yourself
Q: Your page makes 100 parallel calls, and each is slow only 1% of the time. How often is the page slow?

A: About 63% of the time: 1 - 0.99^100. The tail of each part becomes the normal experience of the whole.
