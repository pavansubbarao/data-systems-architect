"""A question becomes a plan, a plan becomes a run, and the run is kept until the code changes."""
import json, os, pathlib, shutil, socket, subprocess, sys, time
import pytest
pytest.importorskip("tree_sitter")
ROOT = pathlib.Path(__file__).parents[1]; sys.path.insert(0, str(ROOT / "scripts"))
import prove
from test_before_merge import RISKY, SAFE, ask, git, project  # noqa: F401


def test_a_web_address_becomes_a_curl():
    assert prove.request("POST /buy/:id").endswith("-X POST http://127.0.0.1:$APP_PORT/buy/FILL_id")
    assert prove.request('@app.route("/redeem/<int:pk>", methods=["POST"])').endswith("-X POST http://127.0.0.1:$APP_PORT/redeem/FILL_pk")
    assert prove.request('@GetMapping("/orders/{orderId}")').endswith("-X GET http://127.0.0.1:$APP_PORT/orders/FILL_orderId")
    assert "FILL_path" in prove.request("redeem")


def test_blanks_are_found_and_passwords_stay_out():
    from urllib.parse import urlsplit
    assert prove.blanks(dict(setup="set seats FILL_start", actions=dict(A="curl /x/FILL_id"), about=dict(why="FILL in prose does not count"))) == ["FILL_id", "FILL_start"]
    url = prove.pg_url(urlsplit("postgres://shop:hunter2@db.internal:5433/shop")); assert url == "postgres://shop:$PGPASSWORD@127.0.0.1:$PORT/shop_proof" and "hunter2" not in url
    assert prove.pg_url(None) == "FILL_proof_database"


def test_habits_of_a_framework_become_a_command(tmp_path):
    import types
    (tmp_path / "bin").mkdir(); (tmp_path / "bin" / "rails").write_text(""); S = types.SimpleNamespace(label=lambda s: s["label"])
    P = types.SimpleNamespace(root=str(tmp_path), files=lambda: ["shop/manage.py"]); f = lambda label, path, entry=None: dict(label=label, path=path, entry=entry, name=label.split(".")[-1])
    assert prove.call(P, S, f("Command.handle", "shop/core/management/commands/sweep.py")) == "python3 shop/manage.py sweep"
    assert prove.call(P, S, f("charge", "shop/pay/tasks.py", ["message", "@shared_task"])) == 'python3 shop/manage.py shell -c "from pay.tasks import charge; charge(FILL_arguments_of_charge)"'
    assert "mutation { orderCancel(FILL_arguments_of_OrderCancel)" in prove.call(P, S, f("OrderCancel.perform_mutation", "shop/api/order.py"))
    assert prove.call(P, S, f("OrderViewSet.destroy", "shop/api/views.py")).endswith("-X DELETE http://127.0.0.1:$APP_PORT/FILL_path_to_OrderViewSet_destroy")
    assert prove.call(P, S, f("SyncJob.perform", "app/jobs/sync_job.rb")) == 'bin/rails runner "SyncJob.perform_now(FILL_arguments_of_SyncJob)"'
    assert prove.call(P, S, f("Ledger.post", "src/Ledger.java")) == "FILL_command_that_runs_Ledger_post"                    # no habit that I know: the whole command is a blank


def test_what_is_true_for_the_project_is_asked_once(tmp_path):
    import types
    P = types.SimpleNamespace(out=str(tmp_path)); d = tmp_path / "03_test" / "proofs"; d.mkdir(parents=True)
    plan = dict(setup="fresh FILL_proof_database", service="FILL_setting_that_sends_the_program_to_the_proof_database run", actions=dict(A="curl /x/FILL_id"), observe='see "postgres://shop@127.0.0.1:$PORT/shop_proof" t')
    assert len(prove.blanks(prove.known(P, plan))) == 3
    (d / "_project.json").write_text(json.dumps({"FILL_proof_database": "postgres://me@127.0.0.1:$PORT/dev_proof", "FILL_setting_that_sends_the_program_to_the_proof_database": 'DB="x y"'}))
    done = prove.known(P, plan); assert prove.blanks(done) == ["FILL_id"] and done["service"] == 'DB="x y" run'
    assert "me@127.0.0.1:$PORT/dev_proof" in done["observe"] and "shop_proof" not in done["observe"]            # the address given to `start` wins


def test_wrong_data_is_a_bug_and_other_answers_are_not():
    normal = ['{"A": ["ok", "done"], "B": ["ok", "already cancelled"], "state": "stock 5"}']; got = lambda state: [dict(normal=normal, leads=[dict(outcome='{"A": ["ok", "done"], "B": ["ok", "done"], "state": "%s"}' % state)])]
    assert prove.judge(1, got("stock 8")) == "bug" and prove.judge(1, got("stock 5")) == "answers"
    assert prove.judge(0, [dict(normal=normal, leads=[])]) == "clean" and prove.judge(2, []) == "not tested"


def test_it_only_drops_what_it_made():
    with pytest.raises(prove.Stop, match="not end in _proof"): prove.do_fresh("postgres://u@127.0.0.1:5432/shop")
    with pytest.raises(prove.Stop, match="not this machine"): prove.do_fresh("postgres://u@db.example.com:5432/shop_proof")
    with pytest.raises(prove.Stop, match="not this machine"): prove.do_start("postgres://u@10.0.0.7:5432/shop")


def proof(project, state, functions):
    d = project / ".data-brain" / "03_test" / "proofs" / "1-redeem"; d.mkdir(parents=True, exist_ok=True)
    (d / "plan.json").write_text(json.dumps(dict(about=dict(row="coupon: redeem")))); (d / "result.json").write_text(json.dumps(dict(state=state, functions=functions)))


def test_a_clean_proof_answers_the_alert_until_the_code_changes(project):
    (project / "views.py").write_text(RISKY); code, out = ask(project); assert code == 1 and out["added"][0]["proof"] is None
    proof(project, "clean", []); code, out = ask(project)
    assert code == 0 and out["added"] == [] and out["proven_safe"][0]["proof"]["number"] == "1"
    proof(project, "clean", [dict(where="views.py::redeem", text="what it was before")]); code, out = ask(project)
    assert code == 1 and out["added"][0]["proof"]["current"] is False
    proof(project, "bug", []); code, out = ask(project); assert code == 1 and out["added"][0]["proof"]["said"] == "bug"
    proof(project, "answers", []); code, out = ask(project); assert code == 1 and out["added"][0]["proof"]["said"] == "answers"


@pytest.mark.skipif(not all(map(shutil.which, ("redis-server", "redis-cli", "node", "curl"))), reason="needs redis-server, redis-cli, node and curl")
def test_the_whole_loop_on_a_small_program(tmp_path):
    with socket.create_server(("127.0.0.1", 0)) as s: port = s.getsockname()[1]
    redis = subprocess.Popen(["redis-server", "--port", str(port), "--save", "", "--bind", "127.0.0.1"], stdout=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try: socket.create_connection(("127.0.0.1", port), .2).close(); break
            except OSError: time.sleep(.1)
        d = tmp_path / "tickets"; shutil.copytree(ROOT / "examples" / "prove" / "tickets", d); (d / ".env").write_text(f"REDIS_URL=redis://127.0.0.1:{port}\n"); git(d, "init", "-q"); git(d, "add", "-A"); git(d, "commit", "-qm", "x")
        run = lambda *a: subprocess.run([sys.executable, str(ROOT / "scripts" / "prove.py"), *a], capture_output=True, text=True)
        r = run("new", str(d), "server.js:14"); assert "1 blanks to fill: FILL_start_value_of_seats" in r.stdout, r.stdout + r.stderr
        assert run("run", str(d), "1").returncode == 2                                              # blanks: nothing is run
        plan = next(d.glob(".data-brain/03_test/proofs/1-*/plan.json")); plan.write_text(plan.read_text().replace("FILL_start_value_of_seats", "1"))
        r = run("run", str(d), "1"); assert r.returncode == 1 and "BUG" in r.stdout and (plan.parent / "replay.html").exists(), r.stdout + r.stderr
        assert "\tbug\t" in (d / ".data-brain/03_test/ledger.tsv").read_text()
        t = (d / "server.js").read_text(); (d / "server.js").write_text(t[:t.index('app.post("/book"')] + (d / "fixed_book.txt").read_text() + t[t.index("http.createServer"):])
        assert "changed since" in run("status", str(d)).stdout
        r = run("rerun", str(d)); assert r.returncode == 0 and "FIXED" in r.stdout, r.stdout + r.stderr
        assert "clean" in run("status", str(d)).stdout
    finally: redis.kill()
