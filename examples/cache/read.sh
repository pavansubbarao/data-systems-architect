#!/usr/bin/env bash
set -eo pipefail
# Cache-aside, as most of us write it: look in the cache, else ask the database and fill the cache.
v=$(redis-cli -p $PORT2 get price:1)
if [ -z "$v" ]; then
  v=$(psql -h 127.0.0.1 -p $PORT -U postgres -Atc 'select amount from price where id = 1')
  redis-cli -p $PORT2 set price:1 "$v" >/dev/null
fi
