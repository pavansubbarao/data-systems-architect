---
id: P10
topic: Batch processing
facts: [F2, F3, F1]
---

# P10: Batch

**Keep inputs untouched and make output a pure function of input. Then any mistake can be rerun.**

## Why it must be so
Big jobs run on many machines for a long time, so something will fail partway. If a task only reads fixed input and writes fresh output, the cure for any failure is to run it again.

Rests on: F2 (one machine is finite); F3 (parts fail, and silence is ambiguous); F1 (distance costs time).

## How it works
- Split the input, process the pieces where they sit, then regroup by key. That regrouping (the shuffle) is where the network cost lives.
- Joins are regrouping too: bring matching keys to the same place. If one side is small, copy it everywhere and skip the shuffle.
- MapReduce saves to disk between steps. Dataflow engines such as Spark and Flink keep more in memory and recompute what is lost.
- Publish by swapping in a complete result, never by editing the live one row by row.
- One huge key can hold up the whole job. Split it, or treat it separately.

## Choose
| When | Then |
|---|---|
| Answer can be hours old | Batch: simplest to reason about and to fix |
| Data fits one machine | One machine and a good query engine. A cluster would only add work |
| Small table joined to a huge one | Broadcast join |

## Ask
- Can we rerun any day and get the same answer?
- Which key is the largest?
- How do readers move from the old output to the new?

## Warning signs
- A job that changes its own input
- Jobs that write to the live database row by row
- No way to rerun last Tuesday

## Prove it
- Run it twice and compare the outputs
- Kill workers mid-run and compare again

## Seen in the wild
What changed: Kleppmann says hardly anyone uses MapReduce now, and the second edition cut most of it. The lasting idea is the one above: fixed input, fresh output, rerun at will. ([source](https://newsletter.pragmaticengineer.com/p/designing-data-intensive-applications))

## Check yourself
Q: A bug wrote wrong totals for a week. What makes this a small problem?

A: Raw input was kept and jobs are pure. Fix the code, rerun seven days, swap the output. If the job had edited its data in place, the truth would be gone.
