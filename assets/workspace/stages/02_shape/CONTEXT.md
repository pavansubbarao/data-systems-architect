# 02_shape: choose shape, storage and change plan

Budget: about 5k tokens.

## Inputs
- Working: ../01_frame/output/frame.md
- Reference: ../../_shared/principles/02-shape.md#Choose
- Reference: ../../_shared/principles/03-storage.md#Choose
- Reference: ../../_shared/principles/04-encoding.md#How it works
- Reference: ../../_shared/decision-format.md

Do NOT load: replication or sharding principles; the raw interview.

## Process
1. Model the entities. Mark each fact shared or owned.
2. Write every query Q1 to Q5 against the model and count lookups.
3. Choose engine, keys and indexes. Each index names the query it serves.
4. Say how a field is added, renamed and removed while old code still runs.
5. Record each choice as a decision.

## Outputs
- `shape.md` with headings Model, Queries served, Decisions

## Human check
Confirm Q1 to Q5 are the real top queries, and that a rename of one shared thing changes one record.
