# MongoDB

Checked 28 December 2026. Settings: no script yet: read `db.adminCommand({getDefaultRWConcern: 1})` and `rs.conf()`.

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| Default reads (`local`) may return data that is rolled back later | A user acts on something that never happened | `majority` for reads that lead to a decision | F3 P05 |
| The default write concern is `majority`, but falls to `w: 1` in some sets with arbiters | Confirmed writes are lost in a failover | Set it yourself; avoid arbiters | F3 P05 |
| Every read preference except `primary` may be old | A user does not see their own change | Primary, or causal sessions with majority | F4 P05 |
| Upserts can create duplicates when there is no unique index | Two documents for one user | Unique index first, then upsert and retry | F5 P07 |
| Reads inside a transaction can be old | Two transactions each see a rule kept, together they break it | Turn the read into a write, for example `findOneAndUpdate` | F5 P07 |
| Transactions live 60 seconds by default | Long jobs abort | Smaller steps with their own saved progress | F2 P07 |
| Expired documents go when a background task gets to them | Expired sessions still work | Check the time in the query as well | F4 P12 |
| Read concern `available` can return orphans on a sharded cluster | Counted twice | Do not use it for decisions | F4 P06 |

Read from the 8.0 manual.

Sources: [Read concern local](https://www.mongodb.com/docs/manual/reference/read-concern-local/), [Write concern](https://www.mongodb.com/docs/manual/reference/write-concern/), [Transactions in production](https://www.mongodb.com/docs/manual/core/transactions-production-consideration/), [Jepsen: MongoDB 4.2.6](https://jepsen.io/analyses/mongodb-4.2.6).
