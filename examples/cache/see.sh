#!/usr/bin/env bash
set -eo pipefail
db=$(psql -h 127.0.0.1 -p $PORT -U postgres -Atc 'select amount from price where id = 1')
copy=$(redis-cli -p $PORT2 get price:1 2>/dev/null); case $copy in *WRONGTYPE*) copy=$(redis-cli -p $PORT2 hget price:1 amount);; esac
[ -z "$copy" ] || [ "$copy" = "$db" ] && echo "copy is right or absent" || echo "database says $db, cache says $copy, and nothing will ever correct it"
