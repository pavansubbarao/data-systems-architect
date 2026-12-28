"""Asyncio: what does a shutdown leave behind? No packages needed.

    python examples/async_shutdown.py

A small worker takes a job from a queue, does it and records the result. A deploy may cancel it
at any point where it waits. The first worker loses the job. The second hands it back.
"""
import asyncio, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from gap_test import cancel_async, report

class World:
    def __init__(self): self.queue, self.working, self.done = ["job-1"], [], []

async def store(target, item):       # stands for a network call: it waits
    await asyncio.sleep(0)
    target.append(item)
    await asyncio.sleep(0)

async def careless(w):
    if not w.queue: return
    job = w.queue.pop()
    await store(w.working, job)
    await asyncio.sleep(0)            # the real work
    if job not in w.done: await store(w.done, job)
    w.working.remove(job)

async def careful(w):
    if not w.queue: return
    job = w.queue[-1]                 # leave it in the queue until the work is recorded
    await asyncio.sleep(0)            # the real work
    if job not in w.done: await store(w.done, job)
    w.queue.remove(job)

def outcome(w, *_): return "done", w.done

if __name__ == "__main__":
    here = [os.path.basename(__file__)]
    for worker in (careless, careful):
        print(f"\n{worker.__name__} worker, cancelled at every wait, then another worker comes along")
        report(cancel_async(World, worker, worker, outcome, here))
