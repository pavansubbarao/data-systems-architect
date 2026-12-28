# 07_prove: try to break it

Budget: about 5k tokens.

## Inputs
- Working: ../01_frame/output/frame.md
- Working: every `Proof:` line (run `python _scripts/check_design.py --proofs`)
- Reference: ../../_shared/principles/01-promises.md#Prove it
- Reference: ../../_shared/principles/05-replication.md#Prove it
- Reference: ../../_shared/principles/12-whole.md#Prove it

Do NOT load: design discussion from earlier stages.

## Process
1. Turn each proof into a drill: setup, action, expected result. Use a test environment.
2. Run load at 2x peak. Record p50 and p99 against the promise.
3. Run the failure drills: kill the leader, drop replies, deliver twice, restore a backup, rebuild a view.
4. Check each invariant after each drill.
5. Record what really happened, including drills not run and why. Never write an expected result as an actual one.

## Outputs
- `evidence.md` with headings Promise vs measured, Drills, Invariants, Not tested

## Human check
Read "Not tested" first. Then decide go, go with known risk, or no-go, and sign with a date.
