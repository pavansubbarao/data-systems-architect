# Debezium, Temporal, Conductor and other glue

Checked 28 December 2026. Settings: no script: read the connector and workflow settings.

| It does this | So this happens | Do | Rests on |
|---|---|---|---|
| Debezium delivers at least once by default | The copy counts twice | Apply by key and position; ignore older positions | F3 P11 |
| Debezium on Postgres holds a slot | A stopped connector fills the disk of the main database | Limit and alert on slot size; heartbeats for quiet tables | F2 F3 P05 |
| Temporal: an activity that was running when its worker died runs again | The card is charged twice | Send one idempotency key for all attempts | F3 P08 |
| Temporal: a workflow's history ends at 51,200 events | Long loops stop | Continue-as-new after a few thousand | F2 P11 |
| Temporal: changed workflow code meets old histories | Running workflows fail after a deploy | Version the change; replay old histories in tests | F6 P04 |
| Conductor: "failed to connect" can mean that the workflow was created (Jepsen, October 2026) | A retry starts a second one | Treat every error as "maybe"; use your own ID | F3 P08 |
| Conductor: some lost or endless runs were fixed only in 5.5.6 (Jepsen, October 2026) | Work marked complete that never ran | Upgrade; look for runs that are too old | F3 P08 |

Sources: [Debezium: exactly once](https://debezium.io/documentation/reference/stable/configuration/eos.html), [Temporal documentation](https://docs.temporal.io/), [Jepsen: Orkes Conductor 5.3.2](https://jepsen.io/analyses/orkes-conductor-5.3.2).
