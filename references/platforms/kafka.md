# Apache Kafka

Checked 28 December 2026. Settings: python scripts/db_check.py kafka:server.properties, also producer and consumer files.

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| A new topic gets one copy by default (`default.replication.factor` 1), and `min.insync.replicas` starts at 1 | `acks=all` is met by the leader alone; a lost broker loses confirmed records | Three copies, `min.insync.replicas` 2 | F3 P05 |
| Brokers do not force each write to disk; safety comes from copies | All copies losing power together lose recent records | Spread copies over power and zones | F3 P05 |
| Exactly-once covers Kafka to Kafka. A database or an email is outside it | The side effect happens twice | Store the offset with the result, or use an idempotency key | F3 P11 |
| Consumers read aborted transactions unless `isolation.level` is `read_committed` | Work is done for things that never happened | Set it when producers use transactions | F5 P07 |
| Positions are committed on a timer by default | Records handed to other threads can be skipped after a crash | Commit after the work | F3 P11 |
| No poll for `max.poll.interval.ms` (5 minutes) and the group gives your partitions away | Two consumers do the same slow job | Smaller batches; fence the write | F3 F4 P08 |
| A group with no saved position starts at the end by default, and positions of an empty group expire | A consumer that was stopped for long silently skips data | `earliest`, or `none` to fail loudly | F6 P11 |
| Order holds inside one partition only; adding partitions moves keys | Two updates of one order overtake each other | Key by the thing that needs order; plan the partition count | F4 P06 |
| A delete marker in a compacted topic is removed after a day by default | A reader that was away longer never sees the delete | Finish a full read within `delete.retention.ms` | F6 P12 |
| A typing mistake makes a new topic (`auto.create.topics.enable` is true) | Data goes where nobody reads | Turn it off | F6 P04 |

Settings read from the 4.4 documentation.

Sources: [Design](https://kafka.apache.org/documentation/#design), [Broker settings](https://kafka.apache.org/documentation/#brokerconfigs), [Consumer settings](https://kafka.apache.org/documentation/#consumerconfigs), [Topic settings](https://kafka.apache.org/documentation/#topicconfigs).
