# MySQL, MariaDB, Galera and Vitess

Checked 28 December 2026. Settings: python scripts/db_check.py mysql://....

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| The default repeatable read still allows lost updates, and later reads in one transaction can change after it writes (Jepsen, 8.0.34) | ORM code that loads, edits and saves loses changes | `FOR UPDATE`, a condition in the write, or serializable | F5 P07 |
| `innodb_flush_log_at_trx_commit` other than 1 answers before the data is safe | A crash loses confirmed commits | Set 1 where a commit is a promise | F3 P05 |
| Galera: even with 1, crashes and partitions lost confirmed writes; healthy clusters showed lost updates and old reads (Jepsen, 12.1.2, open in March 2026) | Every node looks like a primary, but is not | Send conflicting writes to one node; do not rely on reading your write elsewhere | F4 P05 P09 |
| A replica with parallel workers may show commits out of order unless `replica_preserve_commit_order` is on | A reply appears before its question | Turn it on; Jepsen found it off by default on RDS | F4 P05 |
| After a lock timeout only the last statement is undone | The app goes on inside a half-done transaction | On error 1205 roll back and start again | F3 P07 |
| Vitess: a cross-shard transaction can commit on some shards and fail on others, unless 2PC mode is on | Money leaves one side only | Keep what changes together on one shard; or pay for 2PC | F3 P06 P09 |
| Vitess: lookup tables are tables too | GitHub, May 2026: the main key was 64-bit, the lookup key still 32-bit; new review threads failed | Widen every copy of a key | F2 F6 P04 |

Sources: [Jepsen: MySQL 8.0.34](https://jepsen.io/analyses/mysql-8.0.34), [Jepsen: Galera 12.1.2](https://jepsen.io/analyses/mariadb-galera-cluster-12.1.2), [Vitess: scalability](https://vitess.io/docs/23.0/overview/scalability-philosophy/), [GitHub, May 2026](https://github.blog/news-insights/company-news/github-availability-report-may-2026/).
