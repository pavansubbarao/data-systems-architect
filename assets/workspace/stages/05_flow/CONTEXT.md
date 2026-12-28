# 05_flow: connect the source of truth to its views

Budget: about 6k tokens.

## Inputs
- Working: ../01_frame/output/frame.md#Queries and #People
- Working: ../02_shape/output/shape.md
- Working: ../04_correct/output/correct.md#Decisions
- Reference: ../../_shared/principles/10-batch.md#Choose
- Reference: ../../_shared/principles/11-streams.md#Choose
- Reference: ../../_shared/principles/12-whole.md#How it works
- Reference: ../../_shared/decision-format.md

Do NOT load: storage and replication principles.

## Process
1. List every store. Label it source or view. Each fact has exactly one source.
2. For each view: how changes reach it, how stale it may be, how it is rebuilt from nothing.
3. Remove every dual write. Use an outbox or change data capture.
4. Choose batch or stream by how old the answer may be. Batch is the default.
5. Say how a person's data is deleted from the source and from every view, including backups.

## Outputs
- `flow.md` with headings Stores, Rebuild, Deletion, Decisions. "No views needed" is a valid result.

## Human check
For each pair of stores, answer: if they disagree, which one is right?
