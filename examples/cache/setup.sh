#!/usr/bin/env bash
set -eo pipefail
# Database on $PORT, cache on $PORT2. The cache starts empty, or with a copy when WARM=1.
psql -qh 127.0.0.1 -p $PORT -U postgres -c "set client_min_messages=error; drop table if exists price; create table price(id int primary key, amount int, version int); insert into price values (1, 10, 1)"
redis-cli -p $PORT2 del price:1 >/dev/null
[ -z "$WARM" ] || redis-cli -p $PORT2 hset price:1 amount 10 version 1 >/dev/null
