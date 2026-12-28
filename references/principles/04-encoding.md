---
id: P04
topic: Encoding and evolution
facts: [F6, F3]
---

# P04: Evolution

**Old and new code will read each other's data. Make every change safe in both directions.**

## Why it must be so
You cannot upgrade every server, phone and stored row in one instant. During a rollout old code meets new data and new code meets old data, so a format is a contract across time.

Rests on: F6 (everything changes); F3 (parts fail, and silence is ambiguous).

## How it works
- Backward compatible: new code can read old data. Forward compatible: old code can read new data. A rolling upgrade needs both.
- Add optional fields with defaults. Never reuse a field number or change what a field means.
- Old code must carry unknown fields through when it rewrites a record, or it silently erases them.
- JSON is readable but vague about numbers and binary. Protobuf uses numbered fields and a schema. Avro matches the writer's schema with the reader's.
- Data flows through databases, service calls and messages. In a database you are also sending a message to your future self.

## Choose
| When | Then |
|---|---|
| Public API | JSON with a published schema and additive changes |
| Internal services, high volume | Protobuf, with field numbers never reused |
| Event logs and big files | Avro, or Parquet for analytics, with a schema registry |

## Ask
- Which old readers will see this new data?
- Can we roll back after new data has been written?
- Who else reads this table or topic?

## Warning signs
- Deploys that need every service to stop together
- Language-specific object dumps used as storage
- Renaming a field in one step

## Prove it
- Test all four pairs: old and new writer with old and new reader
- Roll back once in staging after writing new data

## Seen in the wild
Reader request: One engineer's review says the book stops short of the hard part: how to run a live migration, and how much downtime is acceptable. See After launch. ([source](https://sxlijin.github.io/2024-02-13-notes-on-ddia))

## Check yourself
Q: How do you rename a column with no downtime?

A: Expand, then contract: add the new column, write both, backfill, move the readers, stop writing the old one, then drop it. Each step can be undone.
