# Cassandra and Scylla

Checked 28 December 2026. Settings: no script yet: read `cassandra.yaml` and the table options.

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| The newest timestamp wins, per cell | A server with a fast clock overrules everyone | Watch clock skew; never read, change and write back | F4 P05 |
| The commit log reaches the disk every 10 seconds by default | Losing all copies at once loses confirmed writes | Copies in different racks; `batch` mode where it matters | F3 P05 |
| Deletes are markers that live 10 days (`gc_grace_seconds` 864000) | If repair does not run within that time, deleted data comes back | Finish a repair inside the window, always | F3 F7 P05 |
| A batch is isolated only inside one partition | Readers see half of it | One partition for what must change together | F5 P07 |
| Reading a queue-like table walks over all its delete markers | It gets slower until reads fail | Do not build queues here | F2 P11 |

Sources: [Dynamo model](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html), [Table options](https://cassandra.apache.org/doc/latest/cassandra/developing/cql/ddl.html), [Jepsen: Scylla 4.2](https://jepsen.io/analyses/scylla-4.2-rc3).
