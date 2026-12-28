#!/usr/bin/env python3
"""Check stage outputs for missing parts and broken links between stages.
   python check_design.py            check everything that exists
   python check_design.py --proofs   list every decision's proof
It checks structure, not whether the design is good. A person judges that."""
import re, sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
FILES = {
    "01_frame": ("frame.md", ["Load", "Promise", "Invariants", "Queries", "People", "Not doing"]),
    "02_shape": ("shape.md", ["Model", "Queries served", "Decisions"]),
    "03_spread": ("spread.md", ["Capacity", "Failover", "Decisions"]),
    "04_correct": ("correct.md", ["Races", "Faults", "Decisions"]),
    "05_flow": ("flow.md", ["Stores", "Rebuild", "Deletion", "Decisions"]),
    "06_build": ("plan.md", ["Slices", "Order", "Rollback"]),
    "07_prove": ("evidence.md", ["Promise vs measured", "Drills", "Invariants", "Not tested"]),
}
FIELDS = ["Choice", "Because", "Rejected", "Gives up", "Proof"]
text, bad, seen, proofs = {}, [], {}, []

def section(body, name):
    m = re.search(rf"^## {re.escape(name)}[ \t]*\n(.*?)(?=^## |\Z)", body, re.M | re.S)
    return m.group(1).strip() if m else None

for stage, (fname, heads) in FILES.items():
    p = root / "stages" / stage / "output" / fname
    if not p.exists():
        continue
    body = text[stage] = p.read_text(encoding="utf-8")
    for h in heads:
        s = section(body, h)
        if s is None:
            bad.append(f"{stage}: missing heading '## {h}'")
        elif not s:
            bad.append(f"{stage}: '## {h}' is empty")
    for d, block in re.findall(r"^### (D\d+):[^\n]*\n(.*?)(?=^### |^## |\Z)", body, re.M | re.S):
        if d in seen:
            bad.append(f"{stage}: {d} is already used in {seen[d]}")
        seen[d] = stage
        for f in FIELDS:
            m = re.search(rf"^- {f}:[ \t]*(.*)$", block, re.M)
            if not m or not m.group(1).strip():
                bad.append(f"{stage}: {d} has no '{f}'")
            elif f == "Because":
                ids = re.findall(r"\bP(\d\d)\b", m.group(1))
                if not ids or not re.search(r"\bF[1-7]\b", m.group(1)):
                    bad.append(f"{stage}: {d} 'Because' must name a principle (P01 to P12) and a fact (F1 to F7)")
                bad += [f"{stage}: {d} cites unknown P{i}" for i in ids if not 1 <= int(i) <= 12]
            elif f == "Proof":
                proofs.append(f"{d} ({stage}): {m.group(1).strip()}")

if "01_frame" in text:
    inv = re.findall(r"^- (I\d+):", section(text["01_frame"], "Invariants") or "", re.M)
    qs = re.findall(r"^- (Q\d+):", section(text["01_frame"], "Queries") or "", re.M)
    if not inv:
        bad.append("01_frame: no invariants written as '- I1: ...'")
    if not qs:
        bad.append("01_frame: no queries written as '- Q1: ...'")
    for stage, ids in (("02_shape", qs), ("04_correct", inv), ("07_prove", inv)):
        if stage in text:
            bad += [f"{stage}: never mentions {i} from the frame" for i in ids if not re.search(rf"\b{i}\b", text[stage])]

if not text:
    sys.exit("No stage outputs yet. Start with stages/01_frame/CONTEXT.md")
if "--proofs" in sys.argv:
    print("\n".join(proofs) or "No decisions yet.")
    sys.exit()
guesses = sum(t.count("ASSUMED:") for t in text.values())
print(f"{len(text)} stage(s), {len(seen)} decision(s), {guesses} marked assumption(s)")
if bad:
    print("\n".join("  FIX  " + b for b in bad))
    sys.exit(1)
print("Structure is complete. Now a person must read it.")
