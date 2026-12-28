# Think first

The routes, principles and testers in this skill are tools. The problem decides which ones earn a place. An experienced architect starts from what must be true, not from a template, and leaves a route when the facts say so. Say it when you do.

Use this for any question that is large, new, stuck, or that arrives with a solution inside it.

## 1. Say the problem without a product name
One sentence a customer would sign: who is hurt, by what, how often, what it costs. "We need Kafka" is not a problem. "Orders reach the warehouse an hour late on Mondays" is.
Ask twice: *what happens if we do nothing?* If the answer is "not much", say so and stop.

## 2. Sort what you were told
| Kind | Test | Treat it as |
|---|---|---|
| Fact | true for everyone, everywhere (F1 to F7, arithmetic) | fixed |
| Rule | someone could change it: a law, a contract, a budget | fixed until its owner says no |
| Habit | "we always do it like this", "everyone uses it" | open |

Most bad designs come from a habit that was written down as a fact. Name at least one habit out loud. Every rule needs the name of a person, not of a department: a person can say why.

## 3. Find the one thing that must never be wrong
Money, a seat, who owns a job, what a person agreed to. For each, answer four questions:
- What is the rule, as a sentence that can be checked by a query?
- **Where is it decided?** One row, one constraint, one partition. If the answer is "in several services", you have found the real problem.
- Who can change it, including clean-up jobs, retries, support staff and imports?
- How would we know that it is already broken? Write the query. Run it, if you may.

Everything else may be late, old or approximate. That is where the savings are.

## 4. Make it smaller before you make it better
In this order, and never backwards: **question** the need, **delete** the part, **simplify** what is left, **speed it up**, and only then **automate** it. (Elon Musk has described nearly the same five steps for his factories.) The common mistake is to make a thing fast that should not exist. If nothing you deleted has to come back, you did not delete enough. A part that is not there cannot fail, page anyone or need a migration.

Then measure the waste: what you spend, divided by the least that nature allows. `fit.py floor` does it for time. A page that takes 900 ms where light needs 12 is not slow because of physics, and that ratio tells you how much is left to win.

## 5. Build up from nothing
Start with one program and one table. Push on it with real numbers and one failure at a time. Add a part only when you can finish this sentence: *"Without it, on this day, this number passes this limit."* Parts that cannot finish the sentence go.

Do the arithmetic on paper first. If two answers differ by ten times, no benchmark is needed. If they differ by 20%, choose the simpler one.

## 6. Fix the class, not the case
For a fault, ask which of these you are doing, and go as high as you can afford:
1. Make the wrong state impossible: a constraint, one owner, one transaction.
2. Make it harmless: safe to repeat, safe to arrive late.
3. Notice it in minutes, and repair it from a source of truth.
4. Ask people to be careful. This is not a fix.

Then ask *why was this easy to get wrong?* and *where else is the same shape?* `survey.py` answers the second question.

## 7. Try to destroy your own answer
- Write a second design that differs in kind, not in brand: no queue at all, or one big nightly job.
- Six months from now this has failed. What was it? Write three stories. Fix the likeliest one.
- What would change your mind? If nothing would, you are defending, not thinking.
- Which step cannot be undone? Decide everything else today; take your time over that one.

## 8. Bet, then buy the cheapest evidence
Before any test, write down how sure you are, in percent. Afterwards, compare. Over ten or twenty bets this shows whether your instinct is worth following, and nobody can move the goal. For collisions, `survey.py bet` keeps the score.

Order the open questions by *how much the answer would change the design*, divided by *how long it takes to find out*. Take the top one. A ten-line script against a throwaway server beats an hour of argument. Then come back to step 2: something you called a fact may have been a habit.

## Report
```
Problem: one sentence, with a number
Must never be wrong: the rule, and where it is decided
Believed but not true: the habit that fell
Answer: the smallest thing that keeps the rule
What we lose by it:
Least sure about: and the test that settles it
```

Human check: the person can tell the problem back in their own words, and it is not the sentence they arrived with.
