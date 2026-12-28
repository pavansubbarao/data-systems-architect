# The seven facts

These are not opinions or best practice. No product removes them; it only chooses who pays for them.

## F1: Distance costs time
Data must travel from where it sits to where it is used. Memory is near, disk is far, another region is very far. Reading neighbours together is cheaper than hopping around.

Forces: [P02](principles/02-shape.md) Shape, [P03](principles/03-storage.md) Storage, [P05](principles/05-replication.md) Copies, [P06](principles/06-sharding.md) Split, [P09](principles/09-agreement.md) Agreement, [P10](principles/10-batch.md) Batch

## F2: One machine is finite
Any single computer runs out of disk, memory, CPU or connections. Past that point data or work must be split.

Forces: [P01](principles/01-promises.md) Promises, [P03](principles/03-storage.md) Storage, [P06](principles/06-sharding.md) Split, [P10](principles/10-batch.md) Batch

## F3: Parts fail, and silence is ambiguous
Disks, processes, networks and people fail. When no reply comes, you cannot tell slow from dead, or 'never arrived' from 'done, reply lost'.

Forces: [P01](principles/01-promises.md) Promises, [P04](principles/04-encoding.md) Evolution, [P05](principles/05-replication.md) Copies, [P07](principles/07-transactions.md) Together, [P08](principles/08-failure.md) Doubt, [P09](principles/09-agreement.md) Agreement, [P10](principles/10-batch.md) Batch, [P11](principles/11-streams.md) Streams, [P12](principles/12-whole.md) Whole

## F4: There is no shared now
News travels at a finite speed and clocks drift. Two machines can honestly disagree about what is true and what came first.

Forces: [P05](principles/05-replication.md) Copies, [P08](principles/08-failure.md) Doubt, [P09](principles/09-agreement.md) Agreement, [P11](principles/11-streams.md) Streams, [P12](principles/12-whole.md) Whole

## F5: Things overlap
Users and processes act at the same time. Any gap between reading a value and acting on it can be invaded.

Forces: [P07](principles/07-transactions.md) Together

## F6: Everything changes
Requirements, code and data formats change while the system runs. Old and new always live side by side for a while.

Forces: [P01](principles/01-promises.md) Promises, [P02](principles/02-shape.md) Shape, [P04](principles/04-encoding.md) Evolution, [P11](principles/11-streams.md) Streams, [P12](principles/12-whole.md) Whole

## F7: Data stands for people
Records drive real decisions about real people, and they outlive the code that wrote them.

Forces: [P12](principles/12-whole.md) Whole
