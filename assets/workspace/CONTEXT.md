# {{NAME}}: the pipeline

Frame it, shape it, spread it, make it correct, connect it, build it, try to break it.

| Stage | Job | Reads | Writes to `output/` | The person checks |
|---|---|---|---|---|
| `01_frame` | agree the promise and the numbers | the person | frame.md | numbers and rules are true |
| `02_shape` | choose the data's shape and storage | 01 | shape.md | top queries are really the top queries |
| `03_spread` | copy and split, only if forced | 01, 02 | spread.md | acceptable loss after a failure |
| `04_correct` | protect every rule from races and faults | 01 to 03 | correct.md | walk one race by hand |
| `05_flow` | connect source of truth to its views | 01, 02, 04 | flow.md | who wins when stores disagree |
| `06_build` | build in thin, tested slices | 02 to 05 | plan.md, code | first slice runs end to end |
| `07_prove` | try to break it | 01, all proofs | evidence.md | go or no-go |

A stage is complete when its `output/` holds its file and the check passes. Stage 03 may honestly conclude "one machine and a standby"; that is a good result.
