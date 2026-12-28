#!/usr/bin/env bash
set -o pipefail
# A reader against a writer, across a database and its cache. Needs Postgres ($1) and Redis ($2) that you can throw away.
cd "$(dirname "$0")"; T="python3 ../../scripts/wire_test.py --to ${1:-127.0.0.1:5432} --also ${2:-127.0.0.1:6379} --setup ./setup.sh --observe ./see.sh"
$T --a ./read.sh --b ./write.sh --mode pause "${@:3}"; [ $? = 1 ] || { echo "The race was not found"; exit 1; }
$T --a ./read_fixed.sh --b ./write_fixed.sh --mode pause || exit 1
echo; echo "The cure for the race does not cure a writer that dies between the two servers:"
WARM=1 $T --a ./write_fixed.sh --b ./read_fixed.sh --mode kill --recover true | head -5; [ ${PIPESTATUS[0]} = 1 ] || exit 1
echo "That needs a time limit on the copy, a retry that survives the crash, or a cache that follows the database log."
