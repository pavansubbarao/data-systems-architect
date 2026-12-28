# Challenge mode

One job: test a popular claim before it shapes a design.

1. Find the claim below, or write it as one plain sentence.
2. Ask: which fact does it ignore? Under what numbers would it be true?
3. Answer **True**, **False** or **Depends**, with the condition, the source and a test for the person's own system.
4. If it is not listed, look up a primary source. Do not add a verdict from memory.

| Claim | Verdict | Why | Source |
|---|---|---|---|
| Our backup job is green, so we can recover. | False | Only a restore proves a backup. GitLab's backup bucket was empty and nobody had been told. | [incident](https://about.gitlab.com/blog/2017/02/10/postmortem-of-database-outage-of-january-31/) |
| When the network heals, the system heals. | False | Retries can keep a system overloaded long after the trigger is gone. The loop is the real cause. | [paper](https://sigops.org/s/conferences/hotos/2021/papers/hotos21-s11-bronson.pdf) |
| Repeatable Read means my reads are safe. | False | Databases use the same name for different guarantees. Test your own case, or lock the row. | [test](https://jepsen.io/analyses/mysql-8.0.34) |
| A lock with an expiry means only one worker runs. | False | A frozen worker does not know its lock has expired. Use a rising token that storage checks. | [author](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html) |
| Kafka gives exactly-once, so duplicates cannot happen. | Depends | The effect can be exactly once inside a boundary you control. The delivery itself may repeat, so writes outside it must be safe to repeat. | [reader](https://sxlijin.github.io/2024-02-13-notes-on-ddia) |
| We will need sharding to scale. | Depends | In Kleppmann's view most workloads now fit on one machine. Show the number one machine cannot meet. | [author](https://newsletter.pragmaticengineer.com/p/designing-data-intensive-applications) |
| Serious systems run in several regions. | Depends | Kleppmann calls it a trade of cost against risk, so it is a business decision. | [author](https://newsletter.pragmaticengineer.com/p/designing-data-intensive-applications) |
| CAP: pick two of three. | False | You cannot opt out of network splits. The useful question is what each part should do while cut off. The authors have suggested retiring the slogan. | [author](https://antithesis.com/bugbash/podcast/re-designing-data-intensive-applications/) |
