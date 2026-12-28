---
id: P03
topic: Storage and retrieval
facts: [F1, F2]
---

# P03: Storage

**An index is a bet: pay on every write so that some reads become cheap.**

## Why it must be so
The cheapest write is adding to the end of a file. The cheapest read is going straight to the answer. One layout cannot give you both, so storage engines choose who pays, and when.

Rests on: F1 (distance costs time); F2 (one machine is finite).

## How it works
- A B-tree keeps sorted pages and updates them in place. Each step skips most of the data, so three or four levels reach hundreds of millions of rows.
- An LSM tree gathers writes in sorted memory, flushes them as files that never change, and merges the files later. Writes are sequential; a read may check several files.
- Both write a log first, so a crash cannot lose what was acknowledged.
- Row layout keeps a whole record together, for apps that fetch one thing. Column layout keeps one field together, for reports that scan millions of rows and read three fields. Similar values side by side also compress well.
- Key order matters: sequential keys land on one page, random keys scatter writes across the tree.

## Choose
| When | Then |
|---|---|
| Point reads, ranges, transactions | B-tree engine such as Postgres or InnoDB |
| Very heavy writes | LSM engine such as RocksDB or Cassandra, with room for compaction |
| Large scans and totals | Column store, fed from the main database |

## Ask
- Which reads justify each index?
- Is the working set in memory?
- How many bytes hit the disk for each byte the user writes?

## Warning signs
- An index for every column
- Heavy reports running on the database that serves users
- Random UUIDs as the primary key of a large, write-heavy table

## Prove it
- Run the query plan for each top query
- Measure writes with and without each index
- Keep writing until compaction or checkpoints start, then read p99

## Seen in the wild
What changed: Many newer databases keep their data in remote object storage that is already replicated, in place of a local disk. The authors call it a different trade-off, not a better one. ([source](https://thenewstack.io/?p=22816228))

## Check yourself
Q: A report needs the average of one field over 100 million rows. Why is a row store slow here?

A: It drags every field of every row off the disk to use just one. A column store reads only that field, and it is compressed.
