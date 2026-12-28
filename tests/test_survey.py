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
    brain = tmp_path / "p" / ".data-brain"; assert len((brain / "CLAUDE.md").read_text().split()) < 260 and (brain / "_map" / "COVERAGE.md").exists() and len(list((brain / "_map" / "stores").iterdir())) == 210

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
    (tmp_path / "s.sql").write_text("CREATE TABLE ghosts (id int);"); (tmp_path / "x.swift").write_text("func a() {}"); p = project(tmp_path, RACE); survey(p); t = (p / ".data-brain" / "_map" / "COVERAGE.md").read_text(); assert "ghosts" in t and "1 .swift" in t

def test_workspace_is_an_icm_and_knows_when_it_is_done(tmp_path):
    p = project(tmp_path, RACE); r = run("check", p); assert r.returncode == 0 and "stage 01 is not done" in r.stdout and "no rules yet" in r.stdout
    for d in ("01_read", "02_rules", "03_test", "04_report"): t = (p / ".data-brain" / d / "CONTEXT.md").read_text(); assert "## Inputs" in t and "## Human check" in t and "Do NOT load" in t
    assert run("note", p, "R1", "too short").returncode == 2 and run("note", p, "R1", "reads the balance, then writes it back without a lock").returncode == 0; assert "1 of 1 that touch data" in run("status", p).stdout
    (p / "app.py").write_text(RACE.replace("n-1", "n-2")); r = run("read", p).stdout; assert "0 of 1 that touch data" in r and "CHANGED" in r
    rules = p / ".data-brain" / "02_rules" / "rules.md"; rules.write_text("## Balance is never below zero\n- Decided at: app.py:4\n"); assert run("check", p).returncode == 0; rules.write_text("## Balance is never below zero\n- Decided at: app.py:400\n"); assert run("check", p).returncode == 1
def test_bets_and_relatives(tmp_path):
    (tmp_path / "b.py").write_text(RACE.replace("wallet", "seats").replace("pay", "book")); p = project(tmp_path, RACE); g, h = [x["id"] for x in survey(p)["gaps"][:2]]
    assert run("bet", p, g, "100").returncode == 2 and run("bet", p, g, "80").returncode == 0 and run("bet", p, g, "20").returncode == 2
    run("mark", p, g, "bug", "wire_test, pause:3"); assert "80% sure, and 100% were bugs" in run("status", p).stdout and run("bet", p, g, "80").returncode == 2 and h in run("like", p, g).stdout
def test_forgotten_copy(tmp_path):
    code = 'def show(c, r):\n    v = r.redis.get("price:1")\n    if not v:\n        v = c.execute("select amount from price where id=1")\n        r.redis.set("price:1", v)\n    return v\ndef raise_it(c, r):\n    c.execute("update price set amount = amount + 1 where id = 1")\n'
    p = project(tmp_path, code); K = "a copy nobody refreshes"; assert any(g["kind"] == K and "raise_it" in g["gap"] for g in survey(p)["gaps"]); project(tmp_path, code + '    r.redis.delete("price:1")\n'); assert not any(g["kind"] == K for g in survey(p)["gaps"])
def test_journey_states_and_shard_key(tmp_path):
    p = project(tmp_path, '@app.post("/ship")\ndef ship(c, id):\n    save(c, id)\ndef save(c, id):\n    c.execute("update orders set status=\'sent\' where id=%s and status=\'paid\'", id)\n    c.execute("insert into log(order_id, customer_id) values(1, 2)")\n'); survey(p); m = p / ".data-brain" / "_map"
    t = (m / "journeys" / "ship.md").read_text(); assert t.index("save") < t.index("update orders") < t.index("insert into log"); assert "| 'sent' | = 'paid' | save |" in (m / "states.md").read_text(); assert "1 of 2 statements name it (50%)" in run("shard", p, "--key", "customer_id").stdout
def test_lock_without_a_second_look(tmp_path):
    code = 'def cancel(c, id):\n    s = Shipment.objects.get(id=id)\n    if s.status == "canceled":\n        raise ValueError\n    undo(s)\ndef undo(s):\n    s = Shipment.objects.select_for_update().get(id=s.id)\n%s    s.status = "canceled"\n    s.save()\nclass Base(models.Model):\n    pass\nclass Shipment(Base):\n    pass\n'
    K = "locks, but never looks again"; p = project(tmp_path, code % ""); G = survey(p)["gaps"]; assert any(g["kind"] == K and "undo" in g["gap"] for g in G) and any(g["thing"] == "shipment" for g in G)     # Shipment is a model only through its parent
    project(tmp_path, code % '    if s.status == "canceled":\n        return\n'); assert not any(g["kind"] == K for g in survey(p)["gaps"])


def test_marked_done_before_it_is_done():
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "scripts"))
    from survey import marks_early
    look = "var seen = await _payments.GetByGatewayIdAsync(id);\nif (seen != null)\n{\n    return Ok();\n}\n"
    save, work = "await _payments.CreateAsync(row);\n", "await ApplyCreditAsync(row);\n"
    assert marks_early(look + save + work)
    assert marks_early("if Payment.objects.filter(ref=ref).exists():\n    return\nPayment.objects.create(ref=ref)\nsend_goods(order)\n")
    assert not marks_early(look + work + save)                                   # work first, proof after
    assert not marks_early(look + "await _audit.CreateAsync(row);\n" + work)     # saves something else
    assert not marks_early(look.replace("!= null", "== null") + save + work)      # stops when it is missing
    assert not marks_early("if Report.exists?(id)\n  return\nend\nRefresh.create(key)\nWorker.perform_async(id)\n")
