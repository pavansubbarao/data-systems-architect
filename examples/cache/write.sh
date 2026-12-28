#!/usr/bin/env bash
set -eo pipefail
# Change the database, then delete the copy.
psql -qh 127.0.0.1 -p $PORT -U postgres -c 'update price set amount = 20, version = version + 1 where id = 1'
redis-cli -p $PORT2 del price:1 >/dev/null
