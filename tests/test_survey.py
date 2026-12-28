"""The project map: does it list every planted fault, stay quiet on safe code, and keep its notes?"""
import json, os, subprocess, sys
import pytest
pytest.importorskip("tree_sitter_java")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); TOOL = os.path.join(ROOT, "scripts", "survey.py")
def run(*a, **k): return subprocess.run([sys.executable, TOOL, *map(str, a)], capture_output=True, text=True, **k)
def survey(p): r = run("map", p, "--json"); assert r.returncode == 0, r.stderr; return json.loads(r.stdout)

def test_big_project(tmp_path):
    subprocess.run([sys.executable, os.path.join(ROOT, "tests", "make_big_project.py"), str(tmp_path / "p"), str(tmp_path / "t.json")], check=True)
    r, truth = survey(tmp_path / "p"), json.load(open(tmp_path / "t.json")); assert r["modules"] == 210
    missed, accused = [], []
    for thing, (kind, lang, fn) in truth.items():
        G = [g for g in r["gaps"] if thing in g["gap"] + g["why"] or fn in g["gap"]]; race = [g for g in G if g["kind"] == "pair" and g["score"] >= 2]; dual = [g for g in G if g["kind"].startswith("two stores")]
        if kind == "race" and not race or kind == "dual" and not dual: missed.append((lang, kind, thing))
        if kind in ("cond", "lock") and (race or dual): accused.append((lang, kind, thing))
    assert not missed and not accused
    brain = tmp_path / "p" / ".data-brain"; assert len((brain / "CLAUDE.md").read_text().split()) < 200 and (brain / "COVERAGE.md").exists() and len(list((brain / "stores").iterdir())) == 210

def project(tmp_path, code, name="app.py"): (tmp_path / name).write_text(code); return tmp_path
RACE = 'def pay(c, id):\n    n = c.execute("select balance from wallet where id=%s", id)\n    if n > 0:\n        c.execute("update wallet set balance=%s where id=%s", n-1, id)\n'
def test_marks_survive_and_only_changes_are_read(tmp_path):
    p = project(tmp_path, RACE); g = survey(p)["gaps"][0]; assert g["thing"] == "wallet" and g["score"] >= 4
    assert run("mark", p, g["id"], "clean").returncode == 2                         # must say what was done
    assert run("mark", p, g["id"], "bug", "wire_test, pause:3").returncode == 0
    (p / "other.py").write_text(RACE.replace("wallet", "seats").replace("pay", "book")); r = survey(p); assert {x["thing"]: x["status"] for x in r["gaps"]} == {"wallet": "bug", "seats": "untested"}
    assert "1 were new or changed" not in run("map", p).stdout and "0 were new or changed" in run("map", p).stdout and "wallet" not in run("next", p).stdout
def test_lock_and_condition_are_quiet(tmp_path):
    p = project(tmp_path, RACE.replace("where id=%s\", id)\n    if", "where id=%s for update\", id)\n    if")); assert all(g["score"] < 2 for g in survey(p)["gaps"])
def test_database_functions_are_read(tmp_path):
    (tmp_path / "f.sql").write_text("create function take(q text) returns void language plpgsql as $$ begin if exists(select 1 from jobs) then update jobs set state = 'x' where id = 1; end if; end $$;")
    p = project(tmp_path, '@app.post("/take")\ndef go(c):\n    c.execute("select take(%s)")\n'); g = survey(p)["gaps"][0]; assert g["thing"] == "jobs" and "go" in g["starts"][0]
def test_it_says_what_it_cannot_see(tmp_path):
    (tmp_path / "s.sql").write_text("CREATE TABLE ghosts (id int);"); (tmp_path / "x.swift").write_text("func a() {}"); p = project(tmp_path, RACE); survey(p); t = (p / ".data-brain" / "COVERAGE.md").read_text(); assert "ghosts" in t and "1 .swift" in t
