# Operate mode

One job: keep a live system honest while it changes and breaks. One working engineer's review lists these topics as missing from the book.

Load: this file, plus one principle file if a row below names a fact you need to explain.
Do not load: the design workspace.

1. **Pick the row.** Most requests need one, not five.
2. **Ask for the two numbers**: how much data may be lost, how long recovery may take. No numbers, no plan.
3. **Write the plan** in the format below. Every step has a check and a way back.
4. **Human check:** the person can say what happens if step 3 fails halfway.

Never run a step on a live system yourself without clear approval for that system and that time. In an active incident: stop the loop first, keep evidence, change one thing at a time.

## Change: Never change shape and meaning in one step.
Rests on F6 (everything changes).
- Expand, write both, backfill, compare, move the readers, contract.
- Backfill in small batches that can stop and resume.
- Decide the point of no return before you start.
- **Never:** take a lock on a busy table without a time limit.
- **Prove it:** roll back once in staging after new data has been written.

## Detect: Silence is not success. Alert on the good thing that did not happen.
Rests on F3 (parts fail, and silence is ambiguous).
- Watch the age of the last good backup, the last event and the slowest replica.
- Alert on lag, lock waits and p99, not only on errors.
- Test that the alert reaches a person.
- **Never:** trust a job because it sent no error.
- **Prove it:** stop the job on purpose and time how long until someone knows.

## Repair: Copies drift. Plan how they are compared and which one wins.
Rests on F4 (there is no shared now), F5 (things overlap).
- Compare counts and checksums on a schedule.
- Name the winner for each pair of stores.
- Repair by replaying from the source, using writes that are safe to repeat.
- **Never:** fix one copy by hand and move on.
- **Prove it:** damage one record in a view and see whether the check finds it.

## Restore: A backup is a belief until it is restored.
Rests on F3 (parts fail, and silence is ambiguous), F7 (data stands for people).
- State how much data may be lost and how long recovery may take.
- Restore automatically every week, then count and query.
- Keep one copy that a mistake on the live system cannot reach.
- **Never:** keep every copy within reach of the same command.
- **Prove it:** restore to an empty machine and time it.

## Overload: Find the loop that keeps you down, not only the spark.
Rests on F2 (one machine is finite), F5 (things overlap).
- Drop work nobody is waiting for any more.
- Cap retries as a share of traffic, with backoff and jitter.
- Shed new load early and cheaply.
- **Never:** let every layer retry on its own.
- **Prove it:** cut the network for 10 seconds at peak load and watch the recovery.

## Storage in the cloud
Object storage changes who does the copying, not the facts. Ask three things: what does one round trip cost, who may overwrite this object, and what is lost if the process dies before its buffer is uploaded? Use the store's own conditional write for "only if unchanged" (S3: `If-Match`, `If-None-Match`; expect 412 when you lost, 409 when you should retry). Check the current vendor documentation first.

## Plan format
```
### Step 1: short name
- Do: the exact action, and who runs it
- Check: what must be true before going on
- Way back: how to undo it, or "none: point of no return"
```
