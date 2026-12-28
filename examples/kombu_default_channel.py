"""A real bug in Kombu, already fixed there, that reading alone missed twice.

Two threads use a connection for the first time. Each should get the same channel.

    pip install "kombu @ git+https://github.com/celery/kombu@c86171acb99645e37b04c773a6951232c26a6932"
    python examples/kombu_default_channel.py      # before the fix: leads

    pip install --force-reinstall --no-deps "kombu @ git+https://github.com/celery/kombu@ffccd1ce16374bf58ea293b191340e737e07da4d"
    python examples/kombu_default_channel.py      # after the fix: none
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from gap_test import interleave, report
from kombu import Connection

def setup():
    c = Connection("memory://")      # in-memory broker: nothing to install or clean up
    c.connect()
    return c

def first_use(c):
    c.default_channel

def observe(c, ra, rb):
    return ra, rb, "open channels", len(c.connection.channels)

if __name__ == "__main__":
    found = report(interleave(setup, first_use, first_use, observe,
                              trace=[os.path.join("kombu", "connection.py")], teardown=lambda c: c.release()))
    sys.exit(1 if found else 0)
