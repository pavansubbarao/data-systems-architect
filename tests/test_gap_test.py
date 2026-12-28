"""Run with: python -m pytest"""
import asyncio, os, subprocess, sys, threading, types
import pytest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from gap_test import check, interleave, interleave_async, show
HERE = [os.path.basename(__file__)]

def world(): return types.SimpleNamespace(n=0, lock=threading.Lock())
def unsafe(w):
    seen = w.n
    w.n = seen + 1
def safe(w):
    with w.lock:
        seen = w.n
        w.n = seen + 1
def total(w, ra, rb): return w.n

def test_finds_a_lost_update():
    with pytest.raises(AssertionError, match="bad outcome"): check(interleave(world, unsafe, unsafe, total, HERE))

def test_is_quiet_when_a_lock_is_held(): check(interleave(world, safe, safe, total, HERE, block=.2))

def test_nothing_tested_is_a_failure():
    with pytest.raises(AssertionError, match="NOTHING WAS TESTED"): check(interleave(world, safe, safe, total, ["no/such/file"]))

def test_replay_gives_the_same_lead():
    first = interleave(world, unsafe, unsafe, total, HERE)["leads"][0]
    assert interleave(world, unsafe, unsafe, total, HERE, only=first[0])["leads"] == [first]

def test_async_lost_update():
    async def a(w): seen = w.n; await asyncio.sleep(0); w.n = seen + 1
    assert interleave_async(world, a, a, total, HERE)["leads"]

def test_fine_steps_find_a_race_inside_one_line():
    def one_line(w): w.n += 1
    assert not interleave(world, one_line, one_line, total, HERE)["leads"]
    assert interleave(world, one_line, one_line, total, HERE, fine=True)["leads"]

def test_failure_can_be_shown(tmp_path):
    page = tmp_path / "r.html"; show(interleave(world, unsafe, unsafe, total, HERE), str(page), world, unsafe, unsafe, HERE)
    assert "Worker A is paused" in page.read_text() and "seen = 0" in page.read_text()

@pytest.mark.parametrize("args", (["scripts/gap_test.py"], ["scripts/labs.py", "all"], ["scripts/walk_test.py"]))
def test_scripts_pass(args): subprocess.run([sys.executable, *args], cwd=ROOT, check=True, capture_output=True)
