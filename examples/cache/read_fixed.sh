#!/usr/bin/env bash
set -eo pipefail
. "$(dirname "$0")/newer.sh"
v=$(redis-cli -p $PORT2 hget price:1 amount)
if [ -z "$v" ]; then
  row=$(psql -h 127.0.0.1 -p $PORT -U postgres -Atc 'select amount, version from price where id = 1'); v=${row%%|*}; version=${row##*|}
  newer "$v" "$version"
fi
