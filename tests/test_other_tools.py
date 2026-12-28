"""The memory tester, the settings check and the search for forgotten actions."""
import json, os, shutil, subprocess, sys
import pytest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); S = os.path.join(ROOT, "scripts")
def run(tool, *a): p = subprocess.run([sys.executable, os.path.join(S, tool), *map(str, a)], capture_output=True, text=True); return p.returncode, p.stdout, p.stderr
RB = "class Box\n  attr_reader :n\n  def initialize = @n = 0\n  def add\n    x = @n\n    @n = x + 1\n  end\nend\nmodule Scenario\n  def self.setup = Box.new\n  def self.a(w) = w.add\n  def self.observe(w) = %s\nend\n"

@pytest.mark.skipif(not shutil.which("ruby"), reason="no ruby")
def test_memory_race_is_found_replayed_and_shown(tmp_path):
    f = tmp_path / "s.rb"; f.write_text(RB % "w.n.to_s"); code, out, _ = run("mem_test.py", f, "--json", "--show", tmp_path / "r.html"); r = json.loads(out); assert code == 1 and r["leads"] and all(x["steady"] for x in r["leads"])
    assert "Failure replay" in (tmp_path / "r.html").read_text(); assert run("mem_test.py", f, "--only", r["leads"][0]["at"])[0] == 1
    assert run("mem_test.py", f, "--trace", "nowhere")[0] == 2                      # nothing tested is not a pass
    f.write_text(RB % "rand.to_s"); code, _, err = run("mem_test.py", f); assert code == 2 and "two different outcomes" in err
def test_kafka_files(tmp_path):
    f = tmp_path / "server.properties"; f.write_text("process.roles=broker\nlog.dirs=/x\n"); code, out, _ = run("db_check.py", f"kafka:{f}"); assert code == 1 and "min.insync.replicas" in out
    f.write_text("process.roles=broker\ndefault.replication.factor=3\nmin.insync.replicas=2\nauto.create.topics.enable=false\n"); assert run("db_check.py", f"kafka:{f}")[0] == 0
    f.write_text("hello=1\n"); assert run("db_check.py", f"kafka:{f}")[0] == 2
def test_settings_check_never_guesses(): assert run("db_check.py", "redis://127.0.0.1:1")[0] == 2 and run("db_check.py", "oracle://x")[0] == 2
PG = os.environ.get("TEST_POSTGRES")
@pytest.mark.skipif(not PG, reason="set TEST_POSTGRES to a throwaway database")
def test_postgres_traps():
    sql = lambda q: subprocess.run(["psql", PG, "-qc", q], capture_output=True, text=True)
    sql("drop table if exists kid, mum; create table mum(id bigint primary key); create table kid(id serial primary key, mum_id int references mum(id)); select setval('kid_id_seq', 2000000000)")
    code, out, _ = run("db_check.py", PG); assert code == 1 and "93% used" in out and "kid.mum_id integer -> bigint" in out and "kid_mum_id_fkey" in out; sql("drop table kid, mum")
def test_forgotten_write_in_source(tmp_path):
    (tmp_path / "a.js").write_text('db.query("update stock set n = n - 1 where id = $1"); redis.del("lock:x")'); code, out, _ = run("discover.py", "--src", tmp_path); assert code == 1 and "update stock" in out and "redis del lock:x" in out and "a.js:1" in out
