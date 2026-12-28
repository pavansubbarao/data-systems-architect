#!/usr/bin/env python3
"""Show which stages have output. Reads file names and times only."""
from pathlib import Path

root = Path(__file__).resolve().parent.parent
newest = 0
for stage in sorted((root / "stages").iterdir()):
    out = stage / "output"
    files = [f for f in out.glob("*") if f.name != ".gitkeep"] if out.exists() else []
    if not files:
        print(f"  todo   {stage.name}")
        continue
    t = max(f.stat().st_mtime for f in files)
    print(f"  {'STALE' if t < newest else 'done '}  {stage.name}: {', '.join(sorted(f.name for f in files))}")
    newest = max(newest, t)
print("STALE = an earlier stage changed later. Reread it and update this one.")
