# What really broke

One job: check a design or a system against failures that others have paid for. Read the question column out loud for the system in front of you.

| Who | What happened | Shape | Fact | Principle | Ask here | Report |
|---|---|---|---|---|---|---|
| AWS, October 2025 | Two copies of the DNS automation overlapped. The slow one wrote an old plan after its check had gone stale; the clean-up of the fast one then deleted that plan. DynamoDB's address was empty | Check and act apart; clean-up by age | F5 F4 | P07 P08 | Where does cleanup delete something a slow worker still uses? | [link](https://aws.amazon.com/message/101925/) |
| AWS, same day | After the repair, EC2 had so many leases to renew that the work timed out before it finished, again and again | A loop that keeps you down after the cause is gone | F2 | P08 | Restart everything at once in a test: does it come back alone? | [link](https://aws.amazon.com/message/101925/) |
| GitHub, September 2026 | A clean-up job slowed down when replicas lagged, but nobody watched the primary, which ran out of connections. A retry loop kept it down | The guard measured the wrong thing | F2 | P01 P08 | What does each background job watch before it speeds up? | [link](https://github.blog/news-insights/company-news/github-availability-report-september-2026/) |
| GitHub, May 2026 | A key had been widened to 64 bits; a lookup table that stores the same key had not | One fact, several homes | F2 F6 | P04 | `db_check.py`: keys running out, narrow foreign keys | [link](https://github.blog/news-insights/company-news/github-availability-report-may-2026/) |
| Heroku, June 2023 | A foreign key used a smaller type than the key it points to | Same as above, three years earlier | F2 F6 | P04 | `db_check.py` | [link](https://status.heroku.com/incidents/2558) |
| GitHub, October 2018 | 43 seconds without a link; the database failed over to the other coast. Both sides had writes the other lacked. A day of repair | Failover without a rule for the lost tail | F4 | P05 P09 | What happens to the last seconds in a failover? | [link](https://blog.github.com/2018-10-30-oct21-post-incident-analysis/) |
| PostHog, February 2026 | An experimental storage setting from early days let one replica delete data that both shared. Alerts watched new data only | Shared storage, two owners; silence read as health | F3 | P05 | Which settings are marked experimental? Who checks old data? | [link](https://posthog.com/handbook/company/post-mortems/2026-02-20-posthog-us-logs-data-loss) |
| LootLocker, April 2026 | A password change crashed the copy process for minutes. The batches in flight were dropped. The old database was deleted ten minutes after the switch | "It is running" taken for "it is complete" | F3 | P10 P12 | Counts and checksums before the switch; keep the source | [link](https://lootlocker.com/blog/db-postmortem-data-loss-during-database-migration/) |
| Ventrata, June 2026 | A backfill made replicas lag. Old code then sent all reads to the primary, which fell over, four times | A fallback that moves the load to the weakest place | F2 F4 | P05 | Turn every fallback on at full load, once | [link](https://status.ventrata.com/incident/931130) |
| CircleCI, April 2025 | After a database upgrade the planner had no statistics; every query read from disk | A step that worked, then was undone by the next | F6 | P03 P04 | `db_check.py`: tables the planner knows nothing about | [link](https://discuss.circleci.com/t/post-incident-report-april-4-2025-delays-in-starting-workflows/53113) |
| GoCardless | A very fast migration waited behind one long read; everything else waited behind the migration | Lock queue | F5 | P04 | `lock_timeout` in every migration | [link](https://gocardless.com/blog/zero-downtime-postgres-migrations-the-hard-parts/) |
| incident.io | Numbers of incidents jumped by 32 after a failover: sequences are reserved in blocks | A promise the store never made | F3 | P09 | Which numbers do users expect without gaps? | [link](https://incident.io/blog/one-two-skip-a-few) |
| GitHub, October 2020 | New ZooKeeper hosts came too fast and formed a second cluster; two Kafka clusters served different truths | Two majorities | F4 | P09 | Change members one at a time | [link](https://github.blog/news-insights/company-news/github-availability-report-october-2020/) |
| Knight Capital, 2012 | Old code on one of eight servers read a reused flag in a new way. 460 million dollars | Old and new code run together | F6 | P04 | Never reuse a field; check that all hosts run the new code | [link](https://dougseven.com/2014/04/17/knightmare-a-devops-cautionary-tale/) |

Four shapes come back again and again:
- **The guard watched something else.** It was healthy; the system was not.
- **Clean-up met a slow worker.** Whatever deletes by age needs to know who still holds on.
- **The fallback was never tried at full load.** It is a second system, with no users until the worst day.
- **One fact lived in several homes.** A key, a flag or a plan was changed in one of them.

Many more: [danluu/post-mortems](https://github.com/danluu/post-mortems).
