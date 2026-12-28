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
ACTS = {"set0": 'ask("set 0")', "show": 'print(ask("get"))', "unsafe": 'n=ask("get"); ask(f"set {n+1}")', "safe": 'ask("add 1")', "silent": 'pass', "broken": 'sys.exit(3)'}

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
    code, res = run("unsafe", "--mode", "pause"); assert code == 1 and [k for k, _ in res[0]["leads"]] == [1]
    code, again = run("unsafe", "--only", "pause:1"); assert code == 1 and again[0]["leads"] == res[0]["leads"]
def test_atomic_update_is_quiet(run): assert run("safe", "--mode", "pause")[0] == 0
def test_kill_before_delivery_is_harmless_here(run): assert run("safe", "--mode", "kill")[0] == 0
def test_lost_reply_means_done_twice(run):
    code, res = run("safe", "--mode", "lost"); assert code == 1 and '"2"' in res[0]["leads"][0][1]
def test_own_rule(run): assert run("safe", "--mode", "lost", "--good", '"[12]"')[0] == 0
def test_program_that_fails_alone_is_refused(run): assert run("broken")[0] == 2
