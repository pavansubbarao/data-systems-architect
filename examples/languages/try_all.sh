#!/usr/bin/env bash
# The same unsafe sale in seven languages, then the safe one. Needs Redis on port 6379 (throwaway!)
# and redis-cli. Languages you do not have are skipped.
cd "$(dirname "$0")"; T=$(mktemp -d); worst=0
command -v go    >/dev/null && go build -o "$T/go" sell.go
command -v rustc >/dev/null && rustc -o "$T/rs" sell.rs
command -v javac >/dev/null && javac -d "$T" Sell.java 2>/dev/null
try() { # name, expected exit code, needed program, command
  command -v "$3" >/dev/null || { printf '%-12s skipped, not installed\n' "$1"; return; }
  python3 ../../scripts/wire_test.py --to "127.0.0.1:${REDIS_PORT:-6379}" --mode pause \
    --setup 'redis-cli -p $PORT set stock 10' --observe 'redis-cli -p $PORT get stock' --a "$4" > "$T/out"; code=$?
  printf '%-12s %s\n' "$1" "$(head -1 "$T/out")"; [ $code = "$2" ] || { cat "$T/out"; worst=1; }
}
try "JavaScript" 1 node  "node sell.js"
try "Go"         1 go    "$T/go"
try "Rust"       1 rustc "$T/rs"
try "Java"       1 javac "java -cp $T Sell"
try "Ruby"       1 ruby  "ruby sell.rb"
try "PHP"        1 php   "php sell.php"
try "Bash"       1 bash  "bash sell.sh"
try "Fixed (JS)" 0 node  "node sell_fixed.js"
rm -rf "$T"; exit $worst
