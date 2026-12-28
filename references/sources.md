# Sources

The principles in this skill are original explanations of widely known engineering ideas. They do not quote or replace the works below; go to those for depth.

- Book: *Designing Data-Intensive Applications*, Martin Kleppmann (1st ed. 2017). 2nd ed. 2026, with Chris Riccomini.
- Streams: Ben Dicken's [DDIA playlist](https://www.youtube.com/playlist?list=PLhgFs9q2EVg_rB-XT1zaJ3k9z0KVGrR2h), 11 videos, Aug to Dec 2025. They follow the 1st edition's 12 chapters.
- Only the titles and chapter markers of the streams were read, not the spoken words. Nothing here should be presented as Ben's own statement.

| Principle | 1st ed. chapter | 2nd ed. chapter | Watch |
|---|---|---|---|
| P01 Promises | 1 | 1, 2 | [8:26 Architecting data systems](https://www.youtube.com/watch?v=G7iU2s7LUzA&t=506s) · [21:37 Monitoring performance](https://www.youtube.com/watch?v=G7iU2s7LUzA&t=1297s) |
| P02 Shape | 2 | 3 | [12:12 Data model evolution](https://www.youtube.com/watch?v=G7iU2s7LUzA&t=732s) · [14:40 Imperative vs declarative](https://www.youtube.com/watch?v=G7iU2s7LUzA&t=880s) · [34:03 Document vs relational](https://www.youtube.com/watch?v=G7iU2s7LUzA&t=2043s) · [41:10 Data redundancy](https://www.youtube.com/watch?v=G7iU2s7LUzA&t=2470s) |
| P03 Storage | 3 | 4 | [6:54 OLTP vs OLAP](https://www.youtube.com/watch?v=LHWgQn8F7tU&t=414s) · [12:22 Index structures](https://www.youtube.com/watch?v=LHWgQn8F7tU&t=742s) · [26:35 Column storage](https://www.youtube.com/watch?v=LHWgQn8F7tU&t=1595s) · [45:36 LSM trees and compaction](https://www.youtube.com/watch?v=LHWgQn8F7tU&t=2736s) |
| P04 Evolution | 4 | 5 | [7:08 Encoding methods](https://www.youtube.com/watch?v=1au8pYTrF3M&t=428s) · [17:04 Thrift and Protobuf](https://www.youtube.com/watch?v=1au8pYTrF3M&t=1024s) · [20:08 Types and schema](https://www.youtube.com/watch?v=1au8pYTrF3M&t=1208s) · [35:12 Avro](https://www.youtube.com/watch?v=1au8pYTrF3M&t=2112s) |
| P05 Copies | 5 | 6 | [3:33 Single leader](https://www.youtube.com/watch?v=lYCFreB8w_w&t=213s) · [14:16 Failover](https://www.youtube.com/watch?v=lYCFreB8w_w&t=856s) · [34:01 Conflict resolution](https://www.youtube.com/watch?v=lYCFreB8w_w&t=2041s) · [37:43 Replication lag](https://www.youtube.com/watch?v=lYCFreB8w_w&t=2263s) · [44:50 Synchronous replication](https://www.youtube.com/watch?v=lYCFreB8w_w&t=2690s) |
| P06 Split | 6 | 7 | [7:15 Range-based sharding](https://www.youtube.com/watch?v=iR07_nnzvQg&t=435s) · [17:47 Database proxies](https://www.youtube.com/watch?v=iR07_nnzvQg&t=1067s) · [26:13 Resharding](https://www.youtube.com/watch?v=iR07_nnzvQg&t=1573s) · [34:08 Hash-based sharding](https://www.youtube.com/watch?v=iR07_nnzvQg&t=2048s) |
| P07 Together | 7 | 8 | [4:28 ACID](https://www.youtube.com/watch?v=AiYvR8yBMaU&t=268s) · [20:16 Isolation levels](https://www.youtube.com/watch?v=AiYvR8yBMaU&t=1216s) · [28:11 MVCC and row versions](https://www.youtube.com/watch?v=AiYvR8yBMaU&t=1691s) · [43:47 Architecture differences](https://www.youtube.com/watch?v=AiYvR8yBMaU&t=2627s) |
| P08 Doubt | 8 | 9 | [2:29 API calls in transactions](https://www.youtube.com/watch?v=hQKzmYUh774&t=149s) · [12:51 Distributed failures](https://www.youtube.com/watch?v=hQKzmYUh774&t=771s) · [22:53 Two Generals problem](https://www.youtube.com/watch?v=hQKzmYUh774&t=1373s) · [37:53 Clock synchronization](https://www.youtube.com/watch?v=hQKzmYUh774&t=2273s) |
| P09 Agreement | 9 | 10 | [7:18 Linearizability](https://www.youtube.com/watch?v=mUrFJ5kyScc&t=438s) · [13:43 Consistency trade-offs](https://www.youtube.com/watch?v=mUrFJ5kyScc&t=823s) · [27:04 Two-phase commit](https://www.youtube.com/watch?v=mUrFJ5kyScc&t=1624s) · [34:43 Locks and overhead](https://www.youtube.com/watch?v=mUrFJ5kyScc&t=2083s) |
| P10 Batch | 10 | 11 | [5:36 MapReduce explained](https://www.youtube.com/watch?v=-UoMAsfCNTI&t=336s) · [31:51 Bf-Tree paper (bonus)](https://www.youtube.com/watch?v=-UoMAsfCNTI&t=1911s) |
| P11 Streams | 11 | 12 | [2:24 Kafka and trade-offs](https://www.youtube.com/watch?v=bWB2rmV3l_k&t=144s) · [8:16 Logs in databases](https://www.youtube.com/watch?v=bWB2rmV3l_k&t=496s) · [22:40 Kafka for resilience](https://www.youtube.com/watch?v=bWB2rmV3l_k&t=1360s) · [37:27 Event ordering](https://www.youtube.com/watch?v=bWB2rmV3l_k&t=2247s) |
| P12 Whole | 12 | 13, 14 | [11:55 Read and write trade-offs](https://www.youtube.com/watch?v=0pKu3lAJVpk&t=715s) · [29:39 Transactions and idempotency](https://www.youtube.com/watch?v=0pKu3lAJVpk&t=1779s) · [46:04 Backup strategies](https://www.youtube.com/watch?v=0pKu3lAJVpk&t=2764s) |

## Ben Dicken's written explainers
- [IO devices and latency](https://planetscale.com/blog/io-devices-and-latency), for P01, P03, P05
- [B-trees and database indexes](https://planetscale.com/blog/btrees-and-database-indexes), for P03
- [Database sharding](https://planetscale.com/blog/database-sharding), for P06
- [Database transactions](https://planetscale.com/blog/database-transactions), for P07
- [Caching](https://planetscale.com/blog/caching), for P12

Published by PlanetScale, a database vendor: strong on mechanisms, naturally favourable to its own products.

## Beyond the book
Checked 28 December 2026. **Read** means the page, or a summary of it, was read. **Listed** means found by title only: say nothing about its content.

| Source | Kind | Status |
|---|---|---|
| [Kleppmann interviewed by Gergely Orosz, April 2026](https://newsletter.pragmaticengineer.com/p/designing-data-intensive-applications) | author | read |
| [Both authors on the second edition, The New Stack, March 2026](https://thenewstack.io/?p=22816228) | author | read |
| [Kleppmann and Jesse Anderson, GOTO Amsterdam](https://gotopia.tech/articles/284) | author | read |
| [Both authors on the BugBash podcast, February 2026](https://antithesis.com/bugbash/podcast/re-designing-data-intensive-applications/) | author | read |
| [Kleppmann: How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html) | author | read |
| [The authors' free reference list, 14 chapters](https://github.com/ept/ddia2-references) | author | read |
| [Notes on DDIA: what a working engineer missed](https://sxlijin.github.io/2024-02-13-notes-on-ddia) | reader | read |
| [System Design Space: second edition summary](https://system-design.space/en/chapter/ddia-book/) | reader | read |
| [GitLab postmortem, January 2017](https://about.gitlab.com/blog/2017/02/10/postmortem-of-database-outage-of-january-31/) | incident | read |
| [GitHub incident analysis, October 2018](https://github.blog/news-insights/company-news/oct21-post-incident-analysis/) | incident | read |
| [Jepsen: MySQL 8.0.34](https://jepsen.io/analyses/mysql-8.0.34) | test | read |
| [Metastable Failures in Distributed Systems, HotOS 2021](https://sigops.org/s/conferences/hotos/2021/papers/hotos21-s11-bronson.pdf) | paper | read |
| [Amazon S3: conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) | vendor docs | read |
| [YouTube: 2nd edition, chapter by chapter](https://www.youtube.com/playlist?list=PLmXyIMnhW-55eY_bQKEROcCA42F-rsEN8) | video series | listed |
| [YouTube: DDIA chapter by chapter](https://www.youtube.com/playlist?list=PL2yiJZFhIp9IkVtKJq8wgEwSElY6HrsDJ) | video series | listed |
| [YouTube: Code of Architecture book club (Russian)](https://www.youtube.com/playlist?list=PLLrf_044z4JrBw4S8bCgf77kPO8xrxczU) | video series | listed |
| [Kleppmann's second edition talk, Monster Scale Summit](https://www.scylladb.com/tech-talk/designing-data-intensive-applications-second-edition/) | author | listed |
