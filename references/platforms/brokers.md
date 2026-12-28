# RabbitMQ and NATS JetStream

Checked 28 December 2026. Settings: no script: read the queue arguments and `sync_interval`.

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| RabbitMQ: with automatic acks a message counts as delivered once it is sent | A consumer crash loses it | Ack by hand, after the work | F3 P11 |
| RabbitMQ: without publisher confirms you do not know that a message arrived | Orders vanish on the way in | Turn confirms on; keep the message until confirmed (outbox) | F3 P08 |
| RabbitMQ 4: quorum queues give up after 20 deliveries by default | A message that keeps failing is dropped, unless there is a dead letter target | Set the dead letter exchange before you need it | F3 P11 |
| RabbitMQ: a delivery without an ack for 30 minutes ends the consumer | Long jobs run twice | Shorter jobs, or raise the limit on purpose | F3 P08 |
| RabbitMQ 4 has no mirrored classic queues | An upgrade leaves queues with one copy | Move to quorum queues first | F6 P04 |
| RabbitMQ: order breaks when messages are requeued or several consumers share a queue | Updates overtake each other | Single active consumer, or a version in the message | F4 P11 |
| NATS JetStream answers before the data is on disk; it syncs about every two minutes by default (Jepsen, 2.12.1) | A shared power cut loses confirmed messages | `sync_interval: always` where a message is a promise | F3 P05 |

Sources: [RabbitMQ: confirms](https://www.rabbitmq.com/docs/confirms), [RabbitMQ: quorum queues](https://www.rabbitmq.com/docs/quorum-queues), [RabbitMQ: consumers](https://www.rabbitmq.com/docs/consumers), [Jepsen: NATS 2.12.1](https://jepsen.io/analyses/nats-2.12.1).
