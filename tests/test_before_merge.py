"""One change at a time: it speaks about what is new, stays quiet about the rest, and sees a fix."""
import json, pathlib, subprocess, sys
import pytest
pytest.importorskip("tree_sitter")
TOOL = pathlib.Path(__file__).parents[1] / "scripts" / "before_merge.py"
SAFE = """from django.db import models, transaction
class Coupon(models.Model):
    left = models.IntegerField()
    class Meta: db_table = "coupon"
def redeem(request, pk):
    with transaction.atomic():
        c = Coupon.objects.select_for_update().get(pk=pk)
        if c.left > 0:
            c.left = c.left - 1
            c.save()
"""
RISKY = SAFE.replace("    with transaction.atomic():\n", "    if True:\n").replace(".select_for_update()", "")


def git(d, *a): subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)


def ask(d, *a):
    r = subprocess.run([sys.executable, str(TOOL), str(d), "--json", "--base", "HEAD", *a], capture_output=True, text=True)
    assert r.returncode in (0, 1), r.stderr
    return r.returncode, json.loads(r.stdout)


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache")); d = tmp_path / "shop"; d.mkdir()
    (d / "views.py").write_text(SAFE); (d / "urls.py").write_text("from django.urls import path\nfrom views import redeem\nurlpatterns = [path('redeem/<int:pk>', redeem)]\n")
    git(d, "init", "-q"); git(d, "add", "."); git(d, "commit", "-qm", "start"); return d


def test_nothing_changed(project): assert ask(project) == (0, dict(base=ask(project)[1]["base"], added=[], proven_safe=[], closed=[], read=[]))


def test_a_harmless_change_is_quiet(project):
    (project / "views.py").write_text(SAFE + "def hello(request):\n    return 'hi'\n"); code, out = ask(project)
    assert code == 0 and not out["added"] and not out["closed"]


def test_it_sees_the_lock_go_and_come_back(project):
    (project / "views.py").write_text(RISKY); code, out = ask(project)
    assert code == 1 and "coupon" in out["added"][0]["gap"] and out["added"][0]["seen"]
    git(project, "commit", "-qam", "risky"); (project / "views.py").write_text(SAFE); code, out = ask(project)
    assert code == 0 and out["closed"]


def test_old_trouble_is_left_alone(project):
    (project / "views.py").write_text(RISKY); git(project, "commit", "-qam", "risky")
    (project / "views.py").write_text("# a comment\n" + RISKY); assert ask(project)[1]["added"] == []


def test_the_brief_names_the_function_and_who_else_saves(project):
    (project / "views.py").write_text(SAFE + """
def give_back(request, pk):
    c = Coupon.objects.get(pk=pk)
    c.left = c.left + 1
    c.save()
"""); r = ask(project)[1]["read"]
    assert [b["function"] for b in r] == ["give_back"] and "coupon" in r[0]["saves"]
    assert any(o["function"] == "redeem" and "takes a lock" in o["care"] for o in r[0]["others"]) and "Why?" in r[0]["ask"][0]


def test_it_says_so_when_it_cannot_name_the_table(project):
    (project / "other.py").write_text("def pay(self, n):\n    self.ledger_service_.update(n)\n"); r = ask(project)[1]["read"]
    assert r and "cannot tell which table" in r[0]["saves"][0]


def test_a_check_inside_the_update_is_not_careless():
    sys.path.insert(0, str(TOOL.parent)); from survey import asks_in_the_update as f
    assert f("App.objects.filter(pk=1).filter(is_active=False).update(is_active=True)")
    assert not f("App.objects.filter(pk=1).update(is_active=True)")
