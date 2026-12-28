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


def test_nothing_changed(project): assert ask(project) == (0, dict(base=ask(project)[1]["base"], added=[], closed=[]))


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
