# 03_spread: copy and split, only if forced

Budget: about 5k tokens.

## Inputs
- Working: ../01_frame/output/frame.md#Load and #Promise
- Working: ../02_shape/output/shape.md
- Reference: ../../_shared/principles/05-replication.md#Choose
- Reference: ../../_shared/principles/05-replication.md#How it works
- Reference: ../../_shared/principles/06-sharding.md#Choose
- Reference: ../../_shared/decision-format.md

Do NOT load: transaction and stream principles.

## Process
1. Work out whether one machine meets the load for 2 years with headroom. Show the arithmetic.
2. Choose the copies: how many, where, and when a write counts as saved. Match the allowed data loss.
3. List reads that may be stale and reads that may not.
4. Split only if step 1 fails. Then choose the key, name the hot spot and say how servers are added.
5. Describe failover: who decides, how the old leader is stopped, how long it takes.

## Outputs
- `spread.md` with headings Capacity, Failover, Decisions

## Human check
Say out loud: "if the main machine burns down now, we lose ___ seconds of data and are down ___ minutes." Accept it or change the design.
