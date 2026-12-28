# 06_build: build in thin, tested slices

Budget: about 6k tokens.

## Inputs
- Working: Decisions sections of stages 02 to 05
- Working: ../04_correct/output/correct.md#Races
- Reference: ../../_shared/principles/04-encoding.md#Prove it
- Reference: ../../_shared/principles/08-failure.md#Prove it

Do NOT load: full principle files; rejected options are settled.

## Process
1. Write `plan.md`: slices in order. Slice 1 is the thinnest path from user to stored data and back.
2. For each slice: the decisions it implements, the test written first, how to undo it.
3. Write the race and fault tests from stage 04 before the code they protect.
4. Build one slice, run its tests, show the result, then start the next.
5. If building shows a decision is wrong, change that stage's output and rerun later stages. Do not patch around it here.

## Outputs
- `plan.md` with headings Slices, Order, Rollback
- code in the project's own repository, linked from the plan

## Human check
Use slice 1 as a real user would, before approving slice 2.
