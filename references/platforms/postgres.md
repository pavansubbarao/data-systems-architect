# PostgreSQL

Checked 28 December 2026. Settings: python scripts/db_check.py postgres://....

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| The default level is read committed: each statement sees a new snapshot | Read in the app, decide, write back: another change is lost | Put the condition in the UPDATE, lock with `FOR UPDATE`, or use serializable | F5 P07 |
| Repeatable read and serializable can refuse a transaction with `could not serialize access` | Without a retry, users see errors under load | Retry the whole transaction from the start, not the last statement | F5 P07 |
| One UPDATE that waits for a lock checks its condition again, but parts read earlier in the same statement (a CTE, a join) stay old | A single clever statement still loses a race | Lock the row first in its own statement, or make one plain UPDATE. Test with `--mode inside` | F5 P07 |
| `SKIP LOCKED` gives an inconsistent view on purpose | Right for picking jobs, wrong for counting or deciding | Use it only to pick work | F5 P11 |
| A replication slot keeps WAL without limit by default | A dead reader fills the disk and the database stops | Set `max_slot_wal_keep_size`; alert on slot lag | F2 F3 P05 |
| Idle transactions have no time limit by default | One forgotten session blocks cleanup and schema changes | Set `idle_in_transaction_session_timeout` | F2 P07 |
| Schema changes need a strong lock, and new queries queue behind the one that waits | A tiny migration behind one long read stops the site | `SET lock_timeout` first, retry later, build indexes `CONCURRENTLY` | F6 P04 |
| A failed `CREATE INDEX CONCURRENTLY` leaves an invalid index | It costs writes and may not enforce uniqueness | Drop it and build again | F3 P03 |
| Sequences do not go back when a transaction fails, and can jump after a failover | Invoice numbers with holes | Never promise numbers without gaps from a sequence | F5 P09 |
| Foreign keys do not create an index on the side that points | Deleting a parent scans the whole child table | Index it | F2 P03 |
| Logical replication does not copy schema changes | The copy stops at the first new column | Change the receiver first | F6 P04 P05 |
| A replica shows commits in log order, the primary in memory order | Two readers can disagree on what came first (Jepsen, RDS clusters) | Send decisions to the writer | F4 P05 |
| After about two billion transactions without vacuum, writes stop | Full outage | Watch `age(datfrozenxid)` | F2 P03 |

Behind a pooler in transaction mode, session state such as session advisory locks, `SET` and `LISTEN` does not belong to you. Look up your pooler's list.

Sources: [Transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html), [Replication settings](https://www.postgresql.org/docs/current/runtime-config-replication.html), [Client settings](https://www.postgresql.org/docs/current/runtime-config-client.html), [Jepsen: RDS for PostgreSQL 17.4](https://jepsen.io/analyses/amazon-rds-for-postgresql-17.4).
