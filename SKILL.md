---
name: data-systems-architect
description: Design, review, build, debug or teach data systems (databases, replication, sharding, transactions, queues, streams, batch) from first principles. Use for "design a system for...", "plan this migration", "can we restore this", "is it true that", "will this scale", "which database", "review this architecture", "why did we lose or duplicate data", "find a bug in this project", "hunt for race conditions" in any language, "map this whole project", "check my database settings", "is Kafka or Redis safe for this", or when learning data-intensive application concepts.
---

# Data Systems Architect

Seven facts about computers force twelve principles. Every design choice should trace back through a principle to a fact, and forward to a test that could prove it wrong.

This file is a catalog. Load only what the route below names. Never read all twelve principles at once.

**The problem comes first.** The routes are tools, not rules. If the request is large, stuck, or arrives with a solution inside it, read [references/think.md](references/think.md) before you pick a route, and leave a route when the facts say so.

## Route

| The person wants to | Mode | Do |
|---|---|---|
| design or build something new | **Design** | copy the workspace, run stages 01 to 07 |
| judge or fix something that exists | **Review** | [references/review.md](references/review.md) |
| hunt for an unreported fault in a codebase | **Find** | [references/find.md](references/find.md) |
| grasp a whole project, 5 or 300 modules, and its gaps | **Survey** | [references/whole-project.md](references/whole-project.md) |
| understand an idea | **Teach** | [references/teach.md](references/teach.md), then one principle file |
| run, migrate, repair, restore or rescue a live system | **Operate** | [references/operate.md](references/operate.md) |
| check a claim, a rule of thumb or someone's advice | **Challenge** | [references/claims.md](references/claims.md) |
| settle one narrow choice | **Decide** | one or two principle files, answer in the decision format |

## Pick the principle

| If the question is about | Read |
|---|---|
| targets, load, percentiles, uptime | [P01 Promises](references/principles/01-promises.md) |
| tables, documents, graphs, what lives together | [P02 Shape](references/principles/02-shape.md) |
| indexes, engines, slow reads or writes, analytics | [P03 Storage](references/principles/03-storage.md) |
| schemas, API versions, rolling deploys | [P04 Evolution](references/principles/04-encoding.md) |
| replicas, failover, stale reads, lost writes | [P05 Copies](references/principles/05-replication.md) |
| splitting data, hot spots, shard keys | [P06 Split](references/principles/06-sharding.md) |
| races, isolation, all-or-nothing | [P07 Together](references/principles/07-transactions.md) |
| timeouts, retries, clocks, locks | [P08 Doubt](references/principles/08-failure.md) |
| leaders, uniqueness, strong consistency, 2PC | [P09 Agreement](references/principles/09-agreement.md) |
| large jobs, joins at scale, reruns | [P10 Batch](references/principles/10-batch.md) |
| events, queues, Kafka, change data capture | [P11 Streams](references/principles/11-streams.md) |
| caches, search copies, source of truth, privacy | [P12 Whole](references/principles/12-whole.md) |

| Also | Read |
|---|---|
| a named product: Postgres, MySQL, Kafka, Redis, MongoDB, DynamoDB and more | [platforms](references/platforms/index.md) |
| a known shape: outbox, saga, lease, cache, cells | [patterns](references/patterns.md) |
| how it went wrong for others | [incidents](references/incidents.md) |
| real settings of a live database, read only | `python scripts/db_check.py postgres://...` |

The seven facts: [references/facts.md](references/facts.md). Sources and video timestamps: [references/sources.md](references/sources.md). Labs: `python scripts/labs.py`.

## Design mode

1. Run `python scripts/new_design.py <name> <target-folder>`. It copies the blank workspace and the principles into it.
2. Open the new workspace's `CLAUDE.md` and follow it. It routes from there.
3. Stop at every human check. The person reads and edits each output before the next stage starts.
4. After each stage run `python _scripts/check_design.py`. Fix what it reports before asking for the check.

One decision only? Use Decide mode.

## Decision format

Used in every mode:

```
### D1: short name
- Choice: what we will do
- Because: P05, F3, and the number or rule from the frame that forces it
- Rejected: the next best option and why it lost
- Gives up: what gets worse because of this choice
- Proof: the test that would show this is wrong
```

## Rules that always hold

- **Numbers first.** No target or load number means no architecture. Estimate, label it as an estimate, and move on.
- **Start with one machine and a standby.** Every added part must name the number or rule that one machine cannot meet.
- **Check current facts** in the vendor's own documentation. Limits, prices and defaults change.
- **Say what is not known.** Mark it `ASSUMED:`.
- **Never run failure drills on live systems** without the person's clear approval for that system and that time.
