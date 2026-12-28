# 01_frame: agree the promise and the numbers

Budget: about 3k tokens.

## Inputs
- Working: what the person says, plus any existing documents they point to
- Reference: ../../_shared/principles/01-promises.md#Ask
- Reference: ../../_shared/principles/01-promises.md#How it works
- Reference: ../../_shared/principles/12-whole.md#Ask

Do NOT load: other principles. No databases or tools are discussed in this stage.

## Process
1. Ask what users do, what must never go wrong, and what is allowed to go wrong for a while.
2. Fill `## Load`: writes per second, reads per second, item size, total size in 2 years, largest single customer. Use `napkin.py`. Label estimates `ASSUMED:`.
3. Fill `## Promise`: p50, p99, uptime, seconds of data loss allowed, minutes to recover.
4. Fill `## Invariants` as `- I1: ...`. Each is a rule that must hold even during a crash or a race.
5. Fill `## Queries` with the top five as `- Q1: ...`, most frequent first.
6. Fill `## People`: personal data held, why, for how long, who could be harmed. Fill `## Not doing`.

## Outputs
- `frame.md` with headings Load, Promise, Invariants, Queries, People, Not doing

## Human check
Read each number and rule aloud and say "true", "false" or "guess". Every later stage inherits the mistakes left here.
