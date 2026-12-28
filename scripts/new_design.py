#!/usr/bin/env python3
"""Create a design workspace: python new_design.py <name> <target-folder>"""
import shutil, sys
from pathlib import Path

if len(sys.argv) != 3:
    sys.exit(__doc__)
name, target = sys.argv[1], Path(sys.argv[2]).expanduser()
root = Path(__file__).resolve().parent.parent
if target.exists() and any(target.iterdir()):
    sys.exit(f"{target} is not empty. Choose a new folder; nothing was changed.")
shutil.copytree(root / "assets/workspace", target, dirs_exist_ok=True)
shutil.copytree(root / "references/principles", target / "_shared/principles")
shutil.copy(root / "references/facts.md", target / "_shared/facts.md")
for stage in sorted((target / "stages").iterdir()):
    (stage / "output").mkdir(exist_ok=True)
for f in ("CLAUDE.md", "CONTEXT.md"):
    p = target / f
    p.write_text(p.read_text(encoding="utf-8").replace("{{NAME}}", name), encoding="utf-8")
print(f"Created {target}\nNext: open {target / 'CLAUDE.md'}")
