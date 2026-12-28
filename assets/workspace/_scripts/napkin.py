#!/usr/bin/env python3
"""Quick arithmetic for design work. All results are estimates.
   python napkin.py load --users 1000000 --per-day 20 --bytes 500 --peak 5
   python napkin.py tail --calls 100 --slow 0.01
   python napkin.py quorum --n 5
   python napkin.py read --items 1000 --kb 16"""
import argparse

a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
s = a.add_subparsers(dest="cmd", required=True)
p = s.add_parser("load"); p.add_argument("--users", type=float, required=True); p.add_argument("--per-day", type=float, required=True); p.add_argument("--bytes", type=float, required=True); p.add_argument("--peak", type=float, default=5, help="peak divided by average"); p.add_argument("--copies", type=int, default=3)
p = s.add_parser("tail"); p.add_argument("--calls", type=int, required=True); p.add_argument("--slow", type=float, required=True, help="chance one call is slow, 0 to 1")
p = s.add_parser("quorum"); p.add_argument("--n", type=int, required=True)
p = s.add_parser("read"); p.add_argument("--items", type=int, required=True, help="random reads, one after another"); p.add_argument("--kb", type=float, default=16)
x = a.parse_args()

def size(b):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if b < 1000:
            return f"{b:.1f} {u}"
        b /= 1000
    return f"{b:.1f} PB"

if x.cmd == "load":
    day = x.users * x.per_day
    print(f"average  {day / 86400:,.0f} per second\npeak     {day / 86400 * x.peak:,.0f} per second (x{x.peak:g})")
    print(f"per year {size(day * x.bytes * 365)} raw, {size(day * x.bytes * 365 * x.copies)} with {x.copies} copies, before indexes")
elif x.cmd == "tail":
    print(f"{1 - (1 - x.slow) ** x.calls:.1%} of requests hit at least one slow call (if calls are independent)")
elif x.cmd == "quorum":
    need = x.n // 2 + 1
    print(f"{x.n} voters: {need} must agree, survives {x.n - need} failure(s)")
else:
    # Rough round-trip figures; measure your own hardware before relying on them.
    for name, us in (("memory", 0.1), ("local NVMe", 50), ("network SSD", 250), ("hard disk", 2000)):
        print(f"{name:12} {x.items * us / 1000:>10,.1f} ms for {x.items:,} reads ({size(x.items * x.kb * 1000)})")
