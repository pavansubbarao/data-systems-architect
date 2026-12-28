#!/usr/bin/env bash
# The same kind of bug in the memory of seven languages: found before the fix, quiet after it.
cd "$(dirname "$0")"; T="python3 ../../scripts/mem_test.py"; bad=0
try() { want=$1; name=$2; shift 2; out=$("$@" 2>&1); got=$?; [ $got = "$want" ] && s=ok || { s=WRONG; bad=1; }; printf '%-6s %-22s %s\n' "$s" "$name" "$(echo "$out" | grep -m1 'gaps tried' || echo "$out" | tail -1)"; }
has() { command -v "$1" >/dev/null || { echo "skip   $1 is not installed"; return 1; }; }
has node && { try 1 "TypeScript" $T typescript/unsafe.ts --trace typescript/; try 0 "TypeScript, fixed" $T typescript/safe.ts --trace typescript/; }
has ruby && { try 1 "Ruby" $T ruby/unsafe.rb; try 0 "Ruby, fixed" $T ruby/safe.rb; }
has javac && { try 1 "Java" $T java/unsafe/Scenario.java; try 0 "Java, fixed" $T java/safe/Scenario.java; }
has go && { try 1 "Go" $T go/gap_scenario_test.go; try 0 "Go, fixed" env SAFE=1 $T go/gap_scenario_test.go; }
has clang && { try 1 "C" $T c/stock.c --flags=-DSAFE=0; try 0 "C, fixed" $T c/stock.c --flags=-DSAFE=1; try 1 "C++" $T cpp/hits.cc --flags=-DSAFE=0; try 0 "C++, fixed" $T cpp/hits.cc --flags=-DSAFE=1; }
has rustc && has clang && { try 1 "Rust" $T rust/wallet.rs; try 0 "Rust, fixed" $T rust/wallet.rs --flags "--cfg safe"; }
exit $bad
