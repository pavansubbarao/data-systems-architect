# Shard it, cache it, or leave it alone

One job: decide with arithmetic from the person's own traffic. Advice about sharding and caching is mostly other people's traffic.

Both add a second home for facts. That is their whole cost, and it never goes away. So the order is fixed: remove the need, then measure, then build, then attack what you built.

Load: this file, then [P06](principles/06-sharding.md) or [P12](principles/12-whole.md) if a fact needs explaining.

## 1. Find the floor
```
python scripts/fit.py floor --measured-ms 900 --km 6000 --trips 7 --mb 0.2
```
What do light, wires and disks need at the least? Divide what you measured by that. Near 1, only distance or less data helps, and a cache near the user is honest. Near 100, nothing is wrong with the machine: look for waiting, repeated trips and missing indexes before you buy a second copy of anything.

## 2. Try to delete the need
| Before you | First |
|---|---|
| cache | add the index; send one query, not forty; ask why the page needs it at all |
| shard | move old rows out; move the one big log table away; buy the bigger machine; add a replica for reads |
| queue | make the work faster; do less of it |

Then ask when ONE machine is full, at today's growth. If that is years away, write the date down and stop.

## 3. Get real traffic
One busy day, one row per request, as CSV: `time, op, txn` and the candidate keys. An access log, `pg_stat_statements` or a proxy log will do. `op` is what happens to the data, not to the cache. No file? Then the answer is a guess; label it `ASSUMED:`.

## 4. Shard: four numbers decide
```
python scripts/survey.py shard PROJECT --key customer_id,order_id     what the code allows
python scripts/fit.py shard day.csv --keys customer_id,order_id --shards 16     what the traffic does
```
1. **Ceiling.** If one value makes 10% of the requests, no number of machines gives more than 10 times. If 10% of requests lack the key, the same. More machines do not move this line; only another key or another design does.
2. **Uneven.** The fullest shard sets the pace. Look at the busiest minute, not the day.
3. **Ask all.** Each request without the key is work for every shard.
4. **Torn apart.** Each writing transaction over two shards is a new way to stop halfway (P07, P08). Above a few percent, change the design first.

A good key is in nearly every query, never changes, and keeps together what must change together. A key that spreads perfectly and tears every order apart is the worst choice on the list, and looks like the best in a load test.

## 5. Cache: five numbers decide
```
python scripts/fit.py cache day.csv --key product_id --load-ms 40
```
1. **Ceiling.** Hits with endless memory. The first read of a key can never hit, and each write takes a hit away. Below about 30%, drop the idea. A short file makes this look worse than it is.
2. **Enough.** The size that gives 90% of the ceiling. Twice the memory seldom gives twice the hits.
3. **Empty cache.** At 95% hits an empty cache sends the database 20 times its normal load. If it cannot take that, the cache is no longer a help but a part that must never fail. Say so out loud, and plan the restart.
4. **Old answers.** The table shows the price of each time limit. Let the owner of the product choose the line.
5. **Stampede.** How many load the same thing at once. One loads, the others wait.

## 6. Attack the copy
```
wire_test.py --to DATABASE --also CACHE --a "read" --b "write" --mode pause,kill
```
The usual code (look, load, fill; on a write, change and delete) has a race that leaves the old value for ever. A reader loads the old row and waits; a writer changes it and deletes nothing, because nothing is there yet; the reader fills in the old value. See `examples/cache`. Cures: fill only if newer, with a version from the row; or a lease from the cache server, as Facebook built for memcached. Neither helps when the writer dies between the two servers. That takes a time limit, or a cache that follows the database log.

In the code, `survey.py` lists each copy, what it is made from, the writers that never refresh it, and copies that are cleared before the change is visible.

## 7. Queues and overload
```
python scripts/fit.py load --rate 800 --work-ms 9 --workers 8 --outage-s 120 --retries 2
```
Waiting explodes near full. At 90% busy, a stop of two minutes takes eighteen to clear, and with retries it may never clear.

## Report
The four or five numbers, the file they came from, what was deleted instead, and the date when the question comes back.

Human check: the person can say which number would have to change for the answer to change.
