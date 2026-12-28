# etcd, CockroachDB and other systems that agree

Checked 28 December 2026. Settings: no script: read the client code for the points below.

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| etcd: a lock ends when its lease does, even if the holder does not know | Two leaders for a moment | Write with the lock's key as a condition in the same transaction | F3 F4 P08 P09 |
| etcd: `serializable` reads may be old | Decisions on old configuration | Leave the default for decisions | F4 P09 |
| etcd holds 2 GB by default | At the limit it takes no more writes | Compact and defragment; keep big things elsewhere | F2 P09 |
| CockroachDB: transactions can fail and must be retried by the client | Errors under contention | Retry the whole transaction; keep outside calls out of it | F5 P07 |
| CockroachDB: keys that count up send all writes to one range | More nodes do not help | Hash-sharded index or random key | F2 P06 |
| An error on commit can mean that it did commit | A blind retry does it twice | Idempotency key | F3 P08 |

Sources: [etcd guarantees](https://etcd.io/docs/v3.6/learning/api_guarantees/), [CockroachDB retries](https://www.cockroachlabs.com/docs/stable/transaction-retry-error-reference), [CockroachDB hash-sharded indexes](https://www.cockroachlabs.com/docs/stable/hash-sharded-indexes), [Jepsen: etcd 3.4.3](https://jepsen.io/analyses/etcd-3.4.3).
