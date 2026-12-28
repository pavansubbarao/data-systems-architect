# DynamoDB, SQS and S3

Checked 28 December 2026. Settings: no script: read the table, queue and bucket settings.

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| DynamoDB reads are eventually consistent unless you ask | Read after write returns the old item | `ConsistentRead` for decisions; better, a condition in the write | F4 P05 |
| Global secondary indexes and streams are always eventually consistent | "Not in the index" is taken as "does not exist"; duplicates follow | Enforce uniqueness with a conditional write on the key | F4 F5 P07 |
| One partition gives at most 3,000 read units and 1,000 write units a second | One famous customer is throttled while the table is idle | Spread the hot key; cache it | F2 P06 |
| Global tables are eventually consistent by default (MREC) | Two Regions sell the last seat | One home Region per item, or MRSC | F4 P05 |
| SQS standard queues can deliver twice, even inside the visibility timeout | Charged twice | Idempotency key in your own database | F3 P11 |
| SQS hides a message for 30 seconds by default, 12 hours at most in total | Slow work is picked up by a second worker | Extend while working; send repeat failures to a dead letter queue | F3 F4 P08 |
| S3 reads are strongly consistent, but the last of two writers wins and two keys are never atomic | A lost update of a manifest file | Conditional write (`If-Match`); write data first, pointer last | F5 P07 P12 |

Sources: [Read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html), [Partition limits](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html), [SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html), [S3 consistency](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html).
