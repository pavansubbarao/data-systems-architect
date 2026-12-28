# 04_correct: protect every rule from races and faults

Budget: about 7k tokens.

## Inputs
- Working: ../01_frame/output/frame.md#Invariants
- Working: ../02_shape/output/shape.md
- Working: ../03_spread/output/spread.md
- Reference: ../../_shared/principles/07-transactions.md#How it works
- Reference: ../../_shared/principles/08-failure.md#Choose
- Reference: ../../_shared/principles/09-agreement.md#Choose
- Reference: ../../_shared/decision-format.md

Do NOT load: batch and stream principles.

## Process
1. For each invariant, write the worst interleaving of two requests as a numbered timeline.
2. For each, write what happens if the process dies after every step, or a reply is lost.
3. Pick the cheapest guard that holds: constraint, atomic update, lock, serializable, idempotency key, fencing token, consensus.
4. Look up the real behaviour of the chosen isolation level in the current documentation for this database and version.
5. Every invariant ID must appear in this output with its guard.

## Outputs
- `correct.md` with headings Races, Faults, Decisions

## Human check
Take one invariant and act out the race with two people and paper. The guard must stop it.
