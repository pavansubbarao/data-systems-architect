# Products and their traps

One job: say what a named product does that surprises people. Load this list, then one page.

The facts are the same everywhere; each product hides them in another place. Defaults change with versions, so check the linked page before you repeat a number. Where a script exists, run it first: it reads the real settings instead of assuming them.

| Product | Read |
|---|---|
| PostgreSQL | [postgres.md](postgres.md) |
| MySQL, MariaDB, Galera and Vitess | [mysql.md](mysql.md) |
| Apache Kafka | [kafka.md](kafka.md) |
| Redis and Valkey | [redis.md](redis.md) |
| MongoDB | [mongodb.md](mongodb.md) |
| DynamoDB, SQS and S3 | [aws.md](aws.md) |
| Cassandra and Scylla | [cassandra.md](cassandra.md) |
| RabbitMQ and NATS JetStream | [brokers.md](brokers.md) |
| Elasticsearch and ClickHouse | [search-analytics.md](search-analytics.md) |
| etcd, CockroachDB and other systems that agree | [coordination.md](coordination.md) |
| Debezium, Temporal, Conductor and other glue | [pipelines.md](pipelines.md) |

Not in the list? Ask the vendor's documentation these seven questions, and write the answers down:
1. When it says "saved", where is the data? (F3)
2. What does a read return right after a write, and from which copy? (F4)
3. What does the default isolation level allow? (F5)
4. Can a message, call or job run twice? (F3)
5. What fills up first, and what happens then? (F2)
6. What happens to the last seconds in a failover? (F4)
7. How does a schema change meet old readers? (F6)

Then look for independent tests, such as [Jepsen](https://jepsen.io/analyses), and public failure reports.
