"""The wire tester against a tiny counter server, so no database is needed. Run with: python -m pytest"""
import json, os, socketserver, subprocess, sys, threading
import pytest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TOOL = os.path.join(ROOT, "scripts", "wire_test.py")

class Counter(socketserver.ThreadingTCPServer):
    daemon_threads = allow_reuse_address = True; n = 0; lock = threading.Lock()
class Talk(socketserver.StreamRequestHandler):
    def handle(self):
        for line in self.rfile:
            w = line.decode().split(); s = self.server
            with s.lock:
                if w[0] == "set": s.n = int(w[1])
                if w[0] == "add": s.n += int(w[1])
                self.wfile.write(f"{s.n}\n".encode())

CLIENT = ('import os,socket,sys;c=socket.create_connection(("127.0.0.1",int(os.environ["PORT"])));f=c.makefile("r")\n'
          'def ask(q): c.sendall((q+"\\n").encode()); return int(f.readline())\n')
ACTS = {"set0": 'ask("set 0")', "show": 'print(ask("get"))', "unsafe": 'n=ask("get"); ask(f"set {n+1}")', "safe": 'ask("add 1")', "silent": 'pass', "hides": 'try: ask("add 1")\nexcept Exception: pass', "broken": 'sys.exit(3)'}

@pytest.fixture
def run(tmp_path):
    srv = Counter(("127.0.0.1", 0), Talk); threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k, v in ACTS.items(): (tmp_path / f"{k}.py").write_text(CLIENT + v)
    cmd = lambda k: f'"{sys.executable}" "{tmp_path / k}.py"'
    def go(a, *more):
        p = subprocess.run([sys.executable, TOOL, "--to", f"127.0.0.1:{srv.server_address[1]}", "--setup", cmd("set0"), "--a", cmd(a),
                            "--observe", cmd("show"), "--json", *more], capture_output=True, text=True)
        return p.returncode, (json.loads(p.stdout) if p.stdout else p.stderr)
    yield go
    srv.shutdown()

def test_race_is_found_and_replayed(run):
    code, res = run("unsafe", "--mode", "pause"); assert code == 1 and [x["at"] for x in res[0]["leads"]] == [1] and res[0]["leads"][0]["steady"]
    code, again = run("unsafe", "--only", "pause:1"); assert code == 1 and again[0]["leads"][0]["outcome"] == res[0]["leads"][0]["outcome"]
def test_atomic_update_is_quiet(run): assert run("safe", "--mode", "pause")[0] == 0
def test_kill_before_delivery_is_harmless_here(run): assert run("safe", "--mode", "kill")[0] == 0
def test_lost_reply_means_done_twice(run):
    code, res = run("safe", "--mode", "lost"); assert code == 1 and '"2"' in res[0]["leads"][0]["outcome"]
def test_broken_connection(run):
    assert run("safe", "--mode", "cut")[0] == 0                     # fails loudly, nothing changed
    code, res = run("hides", "--mode", "cut"); assert code == 1 and '"A": ["ok"' in res[0]["leads"][0]["outcome"]
def test_own_rule(run): assert run("safe", "--mode", "lost", "--good", '"[12]"')[0] == 0
def test_cross_and_third_worker(run):
    assert run("unsafe", "--mode", "cross")[0] == 1
    code, res = run("safe", "--mode", "pause", "--c", "exit 0"); assert code == 0 and "A then B then C" in str(res[0]["normal"])
def test_failure_can_be_shown_and_repeated(run, tmp_path):
    page, script = tmp_path / "r.html", tmp_path / "t.sh"
    code, res = run("unsafe", "--mode", "pause", "--show", str(page), "--write-test", str(script)); steps = res[0]["leads"][0]["story"]
    kinds = [s["kind"] for s in steps]; assert "pause" in kinds and kinds.index("pause") < kinds.index("go") and any(s["who"] == "B" and s["text"] == "set 1" for s in steps)
    assert "Failure replay" in page.read_text() and subprocess.run([str(script)], env={**os.environ, "WIRE_TEST": TOOL}, capture_output=True).returncode == 1
    script.write_text(script.read_text().replace("unsafe.py", "safe.py")); alone = {k: v for k, v in os.environ.items() if k != "WIRE_TEST"}
    assert subprocess.run([str(script)], env=alone, capture_output=True).returncode == 0                          # the bug is fixed
    assert subprocess.run([str(script)], env={**alone, "WIRE_TEST": "/nowhere"}, capture_output=True).returncode == 2      # a missing tool is not a bug
def test_unsteady_outcome_is_refused(run):
    code, why = run("safe", "--observe", "date +%N"); assert code == 2 and "two different outcomes" in why
def test_only_this_machine(run):
    code, why = run("safe", "--to", "192.0.2.1:5432"); assert code == 2 and "not a server on this machine" in why
def test_plan_tries_every_pair(run, tmp_path):
    p = tmp_path / "p.json"; p.write_text(json.dumps({"actions": {"one": f'"{sys.executable}" "{tmp_path / "unsafe"}.py"', "two": f'"{sys.executable}" "{tmp_path / "safe"}.py"'}}))
    code, res = run("safe", "--mode", "pause", "--plan", str(p)); assert code == 1 and [r["pair"] for r in res if r["leads"]] == ["one + one", "one + two"]
def test_running_server(run, tmp_path):
    (tmp_path / "srv.py").write_text(CLIENT.replace("def ask", "import threading;L=threading.Lock()\ndef ask") + """
from http.server import *
used = set()
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        ok = "x" not in used
        if ok:
            k = socket.create_connection(("127.0.0.1", int(os.environ["PORT"]))); k.sendall(b"get\\n"); k.recv(9); k.close(); used.add("x")
        self.send_response(200); self.end_headers(); self.wfile.write(b"yes" if ok else b"no")
ThreadingHTTPServer(("127.0.0.1", int(os.environ["APP_PORT"])), H).serve_forever()""")
    (tmp_path / "call.py").write_text('import os,urllib.request as u;print(u.urlopen("http://127.0.0.1:"+os.environ["APP_PORT"]).read().decode())')
    code, res = run("call", "--mode", "pause", "--service", f'exec "{sys.executable}" "{tmp_path / "srv"}.py"')
    assert code == 1 and '"A": ["ok", "yes"], "B": ["ok", "yes"]' in res[0]["leads"][0]["outcome"]
def test_program_that_fails_alone_is_refused(run): assert run("broken")[0] == 2

def test_a_cache_and_its_database(run, tmp_path):
    """Two servers: the first is the truth, the second a copy. A slow reader brings the old value back."""
    srv = Counter(("127.0.0.1", 0), Talk); threading.Thread(target=srv.serve_forever, daemon=True).start(); both = CLIENT + 'd=socket.create_connection(("127.0.0.1",int(os.environ["PORT2"])));g=d.makefile("r")\ndef copy(q): d.sendall((q+"\\n").encode()); return int(g.readline())\n'
    A = dict(fresh='ask("set 1"); copy("set 0")', read='if not copy("get"): n=ask("get"); copy(f"set {n}")', write='ask("set 2"); copy("set 0")', see='x=copy("get"); print("right" if x in (0, ask("get")) else "old")')
    for k, v in A.items(): (tmp_path / f"{k}2.py").write_text(both + v)
    c = lambda k: f'"{sys.executable}" "{tmp_path / k}2.py"'; more = ["--also", f"127.0.0.1:{srv.server_address[1]}", "--setup", c("fresh"), "--observe", c("see"), "--mode", "pause"]
    code, res = run("safe", *more, "--a", c("read"), "--b", c("write")); srv.shutdown(); assert code == 1, res; assert res[0]["tried"] == 3 and '"old"' in res[0]["leads"][0]["outcome"]
