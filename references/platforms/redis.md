# Redis and Valkey

Checked 28 December 2026. Settings: python scripts/db_check.py redis://....

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| Replication is asynchronous | A failover forgets confirmed writes: locks, counters, dedup keys | Do not keep the only copy of a promise here | F3 P05 |
| `WAIT` makes loss less likely; it does not make Redis strongly consistent | Teams believe it is a commit | Read it as "probably copied" | F4 P09 |
| A primary without persistence that restarts comes back empty, and replicas copy the emptiness | Everything is gone in seconds | Persistence on, or no automatic restart | F3 P05 |
| A lock with a time limit can end while its holder still works | Two holders | Fencing token: the store refuses an older number. The Redis page itself asks for this | F3 F4 P08 |
| Pub/Sub delivers at most once | A subscriber that is away misses it for good | Streams with a group and acks | F3 P11 |
| With an `allkeys` policy, any key can be removed when memory is full | The lock or the queue disappears | Separate cache from state | F2 P12 |
| Commands in a pipeline are not a transaction, and `MULTI` does not undo on an error | Half of the change stays | A script, or `WATCH`; still plan for a crash before the second call | F3 F5 P07 |
| A script blocks the whole server while it runs | One slow script stops everyone | Keep scripts tiny; no `KEYS` | F2 P01 |

Sources: [Replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/), [WAIT](https://redis.io/docs/latest/commands/wait/), [Distributed locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/), [Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/).
