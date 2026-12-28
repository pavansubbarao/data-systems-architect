#!/usr/bin/env python3
"""Walk this skill the way a cold reader would. Usage: python scripts/walk_test.py"""
import os, re, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); bad = []
md = [os.path.join(d, f) for d, _, fs in os.walk(R) for f in fs if f.endswith(".md")]
rel = lambda p: os.path.relpath(p, R).replace(os.sep, "/")
words = {rel(p): len(open(p, encoding="utf-8").read().split()) for p in md}
linked = set()
for p in md:
    for t in re.findall(r"\]\((?!https?:)([^)#\s]+)", open(p, encoding="utf-8").read()):
        q = os.path.normpath(os.path.join(os.path.dirname(p), t)); linked.add(rel(q))
        if not os.path.exists(q) and not rel(p).startswith("assets/"): bad.append(f"broken link in {rel(p)}: {t}")
if words["SKILL.md"] > 750: bad.append(f"SKILL.md holds {words['SKILL.md']} words: move content to a shelf")
for f, n in words.items():
    if f.startswith("references/") and f != "references/sources.md":
        if n > 1200: bad.append(f"{f} holds {n} words: split it")
        if f not in linked: bad.append(f"nothing links to {f}")
seen = {}
for p in md:
    if rel(p).startswith("assets/"): continue
    lines = open(p, encoding="utf-8").read().splitlines()
    for line in (l for l, nxt in zip(lines, lines[1:] + [""]) if not nxt.startswith("|---")):
        s = line.strip("-*| \n")
        if len(s.split()) > 11 and "](" not in s: seen.setdefault(s, set()).add(rel(p))
bad += [f"stored twice ({', '.join(sorted(v))}): {k[:70]}" for k, v in seen.items() if len(v) > 1]
modes = [f for f in ("think", "whole-project", "scale", "review", "find", "testers", "operate", "claims", "teach") if f"references/{f}.md" in words]
print(f"catalog {words['SKILL.md']} words; per mode: " + ", ".join(f"{m} {words[f'references/{m}.md']}" for m in modes))
print("walk test passed" if not bad else "\n".join(bad)); sys.exit(bool(bad))
