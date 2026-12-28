# Elasticsearch and ClickHouse

Checked 28 December 2026. Settings: no script: read the index and table settings.

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| Elasticsearch shows new documents after a refresh, not at once | Save, then search: not there | Read by ID, or wait for the refresh in that one request | F4 P12 |
| Elasticsearch: `index.translog.durability: async` answers before the disk | A crash loses recent writes | Keep `request`, the default | F3 P03 |
| Elasticsearch accepts new fields by itself, up to 1,000 per index | One customer's strange JSON uses them up and writes fail | Set the mapping by hand | F6 P04 |
| Elasticsearch is a copy | Teams treat it as the truth and cannot rebuild it | Keep the source; practise a full rebuild | F3 P12 |
| ClickHouse replicas copy in the background | The next query, on another replica, misses your insert | Quorum insert, or read where you wrote | F4 P05 |
| ClickHouse `ReplacingMergeTree` removes duplicates at some unknown time | Totals are too high until then | `FINAL`, or group by key in the query | F4 P10 |
| ClickHouse: many small inserts make too many parts | Inserts are refused | Batch, or async inserts | F2 P03 |
| ClickHouse zero-copy replication is experimental | PostHog, February 2026: one replica deleted all shared data parts; eight hours passed before anyone knew | Do not use it; turn on versioning in the bucket; watch old data too | F3 P05 |

Sources: [Translog settings](https://www.elastic.co/docs/reference/elasticsearch/index-settings/translog), [ReplacingMergeTree](https://clickhouse.com/docs/engines/table-engines/mergetree-family/replacingmergetree), [PostHog post-mortem](https://posthog.com/handbook/company/post-mortems/2026-02-20-posthog-us-logs-data-loss).
