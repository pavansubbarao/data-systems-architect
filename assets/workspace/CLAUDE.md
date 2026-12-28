# {{NAME}}

A data system design, from promise to proof. What leaves: a tested design with every choice traced to a reason.

Folders carry order, contracts carry the work, files carry the state. Load only what the current contract lists.

## Where things live

| Folder | Holds |
|---|---|
| `stages/01..07` | the pipeline, in order |
| `_shared/` | principles, facts and the decision format; never changes during a run |
| `_scripts/` | status, checks, arithmetic |

## Route

| If | Go to |
|---|---|
| starting | `stages/01_frame/CONTEXT.md` |
| a stage was approved | the next numbered stage's `CONTEXT.md` |
| asked for status | run `python _scripts/status.py`; read nothing |
| an output changed after approval | rerun every later stage that lists it as input |
| arithmetic is needed | run `python _scripts/napkin.py --help` |

Never load all of `_shared/principles/`.

## The one rule

Nothing moves forward until `_scripts/check_design.py` passes and a person has read the output.
