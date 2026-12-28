#!/usr/bin/env bash
set -eo pipefail
. "$(dirname "$0")/newer.sh"
row=$(psql -qh 127.0.0.1 -p $PORT -U postgres -Atc 'update price set amount = 20, version = version + 1 where id = 1 returning amount, version'); v=${row%%|*}; version=${row##*|}
newer "$v" "$version"
