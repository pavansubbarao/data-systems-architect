---
id: P02
topic: Data models and query languages
facts: [F1, F6]
---

# P02: Shape

**Store data in the shape of its relationships. The shape decides which questions are cheap.**

## Why it must be so
Distance costs time, so things that are read together should sit together. But anything stored in two places must be changed in two places. Every data model is a different answer to that tension.

Rests on: F1 (distance costs time); F6 (everything changes).

## How it works
- A document keeps one whole tree together: one trip to load, awkward when many trees share the same thing.
- Tables store each fact once and join at read time: flexible questions, more hops.
- A graph treats connections as the main data. It suits paths of unknown length, such as friends of friends.
- Refer to shared things by an ID that means nothing to humans. Meaning changes, and meaningless IDs do not have to.
- Say what you want (declarative) and let the engine find how. It can then use new indexes or more cores without changing your code.

## Choose
| When | Then |
|---|---|
| One-to-many tree, loaded whole | Document, or a JSON column in a relational table |
| Many-to-many, or questions you cannot predict | Relational |
| Connections of unknown depth | Graph model, or recursive queries for small cases |

## Ask
- What are the top five questions this data must answer?
- Which facts are shared, and who owns each one?
- What is always loaded together?

## Warning signs
- The same name or price copied into many records with no owner
- Joins rebuilt by hand in application loops
- Picking a database before listing the queries

## Prove it
- Write the top queries against the model and count the lookups in each
- Rename one shared thing and count how many records must change

## Seen in the wild
Authors' view: Kleppmann warns that very scalable designs bake in today's common questions and become hard to change. Relational tables stay easy to reshape while you are still learning the workload. ([source](https://gotopia.tech/articles/284))

## Check yourself
Q: Profiles are stored as documents with the company name typed inside. The company renames itself. What went wrong?

A: A shared fact was copied. Store a company ID in the profile and the name once. Then one write fixes every profile.
