#!/usr/bin/env bash
# The whole loop on two small programs: write the proof, run it, fix the code, run it again.
# Needs a throwaway Redis (REDIS_PORT, default 6379) and a local Postgres that may make databases
# (PG, default postgres://postgres@127.0.0.1:5432, password in PGPASSWORD), node, psycopg2, psql and curl.
set -e; cd "$(dirname "$0")"; S="$PWD/../../scripts"; T=$(mktemp -d); PG=${PG:-postgres://postgres@127.0.0.1:5432}; RP=${REDIS_PORT:-6379}
drop() { psql -q "$PG/postgres" -c 'drop database if exists shopdemo with (force)' -c 'drop database if exists shopdemo_proof with (force)' -c 'drop database if exists shopdemo_proof_start with (force)' 2>/dev/null; }
trap 'rm -rf "$T"; drop' EXIT
want() { code=0; "${@:2}" || code=$?; [ $code = "$1" ] || { echo "expected exit $1, got $code: ${*:2}"; exit 1; }; }
swap() { python3 - "$1" "$2" "$3" "$4" <<'P'
import sys; f, new, a, b = sys.argv[1:]; t = open(f).read(); open(f, "w").write(t[:t.index(a)] + open(new).read() + "\n" + t[t.index(b):])
P
}
repo() { cp -r "$1" "$T/"; cd "$T/$1"; git init -q; git add -A; git -c user.name=t -c user.email=t@t commit -qm start; }

echo "== JavaScript and Redis: one seat, two buyers"
( repo tickets; echo "REDIS_URL=redis://127.0.0.1:$RP" > .env
  python3 "$S/prove.py" new . server.js:14 | tee out; grep -q "1 blanks to fill: FILL_start_value_of_seats" out
  sed -i.bak 's/FILL_start_value_of_seats/1/' .data-brain/03_test/proofs/1-*/plan.json
  want 1 python3 "$S/prove.py" run . 1
  swap server.js "$OLDPWD/tickets/fixed_book.txt" 'app.post("/book"' 'http.createServer'
  python3 "$S/prove.py" status . | grep -q "changed since"
  want 0 python3 "$S/prove.py" rerun . )

echo; echo "== Python and Postgres: one coupon, two shoppers"
( drop; psql -q "$PG/postgres" -c 'create database shopdemo'; psql -q "$PG/shopdemo" -f coupons/seed.sql
  repo coupons; echo "DATABASE_URL=${PG/@/:secret@}/shopdemo" > .env
  python3 "$S/prove.py" new . redeem | tee out; grep -q "Nothing to fill in" out
  python3 "$S/prove.py" start . "$PG/shopdemo"
  want 1 python3 "$S/prove.py" run . 1
  swap app.py "$OLDPWD/coupons/fixed_redeem.txt" 'def redeem' 'class Web'
  want 0 python3 "$S/prove.py" rerun .
  [ "$(psql -Atq "$PG/shopdemo" -c 'select left_uses from coupon')" = 1 ] || { echo "the real database was touched"; exit 1; }
  ! grep -rq "secret" .data-brain || { echo "a password was written to a file"; exit 1; } )
echo; echo "Both bugs were proven, and both fixes were proven."
