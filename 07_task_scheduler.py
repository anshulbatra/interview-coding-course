"""
07 — Task Scheduler / Job Queue
=================================
Build a job queue that runs tasks. Each part adds more sophistication:
ordering, priority, dependencies, retries, and parallel workers.

WHY THIS IS ASKED:
  Every company has a job system (Stripe's background workers, Rippling's
  payroll runs). This tests: queue design, graph algorithms (topological
  sort), retry patterns, and concurrency.

Run: uv run python 07_task_scheduler.py
"""

import heapq
import time
import random
from collections import deque, defaultdict
from concurrent.futures import ThreadPoolExecutor


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — FIFO Queue
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Tasks are added to the queue. Run them in FIFO order.
#   Each task is a callable (a function). Return a list of results.
#
# KEY IDEA:
#   deque with appendleft/pop or collections.deque with append/popleft.
#   This is a textbook FIFO queue.

class FIFOScheduler:
    def __init__(self):
        self._queue = deque()

    def add_task(self, task_id, fn, *args):
        self._queue.append((task_id, fn, args))

    def run_all(self):
        results = []
        while self._queue:
            task_id, fn, args = self._queue.popleft()
            result = fn(*args)
            results.append({"task_id": task_id, "result": result})
        return results


section("PART 1 — FIFO Queue")

scheduler = FIFOScheduler()
scheduler.add_task("t1", lambda x: x * 2, 5)
scheduler.add_task("t2", lambda x, y: x + y, 3, 4)
scheduler.add_task("t3", str.upper, "hello")

results = scheduler.run_all()
for r in results:
    print(f"  {r}")

assert results[0] == {"task_id": "t1", "result": 10}
assert results[1] == {"task_id": "t2", "result": 7}
assert results[2] == {"task_id": "t3", "result": "HELLO"}
print("  ✓ Part 1 passed")

print("""
  INTERVIEW NOTES:
  • deque.popleft() is O(1). list.pop(0) is O(n) — never use list as a queue.
  • Passing *args to the task function makes the scheduler generic.
  • Part 2 adds priority levels — higher priority tasks run first.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — Priority Queue
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Tasks now have a priority: LOW=2, MEDIUM=1, HIGH=0.
#   Tasks with lower priority number run FIRST.
#   Tasks with equal priority run in FIFO order (insertion order).
#
# KEY IDEA:
#   Use heapq (min-heap). Push (priority, counter, task_id, fn, args).
#   The counter ensures FIFO ordering within the same priority level.

class PriorityScheduler:
    HIGH   = 0
    MEDIUM = 1
    LOW    = 2

    def __init__(self):
        self._heap    = []
        self._counter = 0   # tie-breaker for equal priority (FIFO)

    def add_task(self, task_id, fn, priority=1, *args):
        heapq.heappush(self._heap, (priority, self._counter, task_id, fn, args))
        self._counter += 1

    def run_all(self):
        results = []
        while self._heap:
            priority, _, task_id, fn, args = heapq.heappop(self._heap)
            result = fn(*args)
            results.append({"task_id": task_id, "priority": priority, "result": result})
        return results


section("PART 2 — Priority Queue")

psched = PriorityScheduler()
psched.add_task("low1",  lambda: "low first",   priority=PriorityScheduler.LOW)
psched.add_task("high1", lambda: "high first",  priority=PriorityScheduler.HIGH)
psched.add_task("med1",  lambda: "medium",      priority=PriorityScheduler.MEDIUM)
psched.add_task("high2", lambda: "high second", priority=PriorityScheduler.HIGH)

results = psched.run_all()
for r in results:
    print(f"  {r}")

assert results[0]["task_id"] == "high1"   # HIGH runs first, inserted first
assert results[1]["task_id"] == "high2"   # HIGH, inserted second
assert results[2]["task_id"] == "med1"    # MEDIUM
assert results[3]["task_id"] == "low1"    # LOW last
print("  ✓ Part 2 passed")

print("""
  INTERVIEW NOTES:
  • The counter prevents heapq from trying to compare fn objects (which
    have no natural ordering). (priority, counter, ...) ensures ties
    are broken by insertion order — never reach the fn comparison.
  • heapq is a MIN-heap in Python. Lower number = higher priority.
    If you want "5 = highest priority", negate: push (-priority, ...).
  • Part 3 adds task dependencies: B cannot run until A completes.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Task Dependencies (Topological Sort)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Tasks can declare dependencies: task B depends_on [A, C] means
#   B cannot start until A AND C have completed.
#   Run tasks in a valid order (topological order).
#   If there's a cycle → raise an error.
#
# KEY IDEA:
#   Kahn's algorithm (BFS topological sort):
#   1. Compute in-degree for each node.
#   2. Start with nodes that have in-degree = 0 (no dependencies).
#   3. When a node is processed, decrement in-degree of its dependents.
#   4. If a dependent reaches in-degree 0, add it to the queue.
#   5. If processed count < total tasks → cycle detected.

class DependencyScheduler:
    def __init__(self):
        self._tasks   = {}    # task_id → (fn, args)
        self._deps    = defaultdict(set)   # task_id → set of dependency ids
        self._rdeps   = defaultdict(set)   # task_id → set of tasks that depend on it

    def add_task(self, task_id, fn, depends_on=None, *args):
        self._tasks[task_id] = (fn, args)
        if depends_on:
            for dep in depends_on:
                self._deps[task_id].add(dep)
                self._rdeps[dep].add(task_id)

    def run_all(self):
        # Kahn's algorithm
        in_degree = {tid: len(deps) for tid, deps in self._deps.items()}
        for tid in self._tasks:
            if tid not in in_degree:
                in_degree[tid] = 0

        queue   = deque([tid for tid, d in in_degree.items() if d == 0])
        results = []

        while queue:
            task_id = queue.popleft()
            fn, args = self._tasks[task_id]
            result = fn(*args)
            results.append({"task_id": task_id, "result": result})

            for dependent in self._rdeps[task_id]:
                in_degree[dependent] -= 1
                if in_degree[dependent] == 0:
                    queue.append(dependent)

        if len(results) < len(self._tasks):
            raise ValueError("Cycle detected in task dependencies")

        return results


section("PART 3 — Task Dependencies")

dsched = DependencyScheduler()
dsched.add_task("setup",   lambda: "setup done")
dsched.add_task("build",   lambda: "build done",   depends_on=["setup"])
dsched.add_task("test",    lambda: "tests pass",   depends_on=["build"])
dsched.add_task("lint",    lambda: "lint clean",   depends_on=["setup"])
dsched.add_task("deploy",  lambda: "deployed",     depends_on=["test", "lint"])

results = dsched.run_all()
for r in results:
    print(f"  {r}")

# Verify setup is first, deploy is last
task_order = [r["task_id"] for r in results]
assert task_order[0] == "setup"
assert task_order[-1] == "deploy"
# Both test and lint must come before deploy
assert task_order.index("test")  < task_order.index("deploy")
assert task_order.index("lint")  < task_order.index("deploy")
assert task_order.index("build") < task_order.index("test")
print("  ✓ Part 3 passed")

# Test cycle detection
dsched_cycle = DependencyScheduler()
dsched_cycle.add_task("a", lambda: "a", depends_on=["b"])
dsched_cycle.add_task("b", lambda: "b", depends_on=["a"])
try:
    dsched_cycle.run_all()
    print("  FAIL: should have raised")
except ValueError as e:
    print(f"  Cycle correctly detected: {e}")

print("""
  INTERVIEW NOTES:
  • Kahn's BFS is usually preferred over DFS topological sort in
    interviews because it naturally gives you the execution order AND
    cycle detection in one pass.
  • DFS approach: use 3-color marking (white/grey/black). A back-edge
    to a grey node means a cycle.
  • "depends_on" = prerequisite. Build a directed edge: dependency → dependent.
  • Part 4 adds retry logic for tasks that raise exceptions.
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Retry with Exponential Backoff
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Tasks can fail (raise an exception). Add retry logic:
#     max_retries: how many times to retry before giving up.
#     base_delay: initial wait time between retries (seconds).
#     Backoff: delay doubles on each retry (exponential backoff).
#   Return status "success" or "failed" in the result.
#
# KEY IDEA:
#   Wrap task execution in a retry loop.
#   Delay = base_delay * (2 ^ attempt).
#   In interviews, use time.sleep for real delays OR mock the sleep.

def run_with_retry(task_id, fn, args, max_retries=3, base_delay=0.01):
    last_error = None
    for attempt in range(max_retries + 1):
        try:
            result = fn(*args)
            return {"task_id": task_id, "status": "success",
                    "result": result, "attempts": attempt + 1}
        except Exception as e:
            last_error = e
            if attempt < max_retries:
                delay = base_delay * (2 ** attempt)
                time.sleep(delay)
    return {"task_id": task_id, "status": "failed",
            "error": str(last_error), "attempts": max_retries + 1}


section("PART 4 — Retry with Exponential Backoff")

call_count = [0]

def flaky_task():
    call_count[0] += 1
    if call_count[0] < 3:
        raise ConnectionError("network timeout")
    return "success after retries"

result = run_with_retry("network_call", flaky_task, args=(), max_retries=3, base_delay=0.01)
print(f"  {result}")
assert result["status"]   == "success"
assert result["attempts"] == 3   # failed on attempt 1,2 → succeeded on attempt 3

# Test exhausted retries
result_fail = run_with_retry("always_fails", lambda: 1/0, args=(), max_retries=2, base_delay=0.01)
print(f"  {result_fail}")
assert result_fail["status"] == "failed"
print("  ✓ Part 4 passed")

print("""
  Backoff delays for base_delay=1s:
    attempt 0: delay = 1 * 2^0 = 1s
    attempt 1: delay = 1 * 2^1 = 2s
    attempt 2: delay = 1 * 2^2 = 4s

  INTERVIEW NOTES:
  • Add jitter (random delay) in production to avoid "thundering herd":
      delay = base_delay * (2**attempt) + random.uniform(0, 0.1)
  • Idempotent tasks are safe to retry. Non-idempotent tasks (e.g., send
    email) need a deduplication key — see Problem 09.
  • Part 5 runs multiple workers in parallel using a thread pool.
""")


# ══════════════════════════════════════════════════════════════
# PART 5 — Multiple Workers (Thread Pool)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Run tasks concurrently with a fixed number of worker threads.
#   All tasks still get executed; results are collected when done.
#
# KEY IDEA:
#   ThreadPoolExecutor from concurrent.futures is the standard Python
#   way to run a bounded pool of threads. It handles worker lifecycle.
#
# APPROACH:
#   Submit all tasks to the pool. Collect futures. Wait for completion.

class ParallelScheduler:
    def __init__(self, workers=4):
        self.workers = workers

    def run_all(self, tasks):
        """tasks: list of (task_id, fn, args)"""
        results = []
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = {
                pool.submit(fn, *args): task_id
                for task_id, fn, args in tasks
            }
            for future, task_id in futures.items():
                try:
                    results.append({"task_id": task_id, "result": future.result()})
                except Exception as e:
                    results.append({"task_id": task_id, "error": str(e)})
        return results


section("PART 5 — Parallel Workers")

def slow_task(n):
    time.sleep(0.05)
    return n * n

tasks = [(f"t{i}", slow_task, (i,)) for i in range(8)]

start = time.monotonic()
psched2 = ParallelScheduler(workers=4)
results = psched2.run_all(tasks)
elapsed = time.monotonic() - start

print(f"  Ran 8 tasks, 4 workers, each 50ms")
print(f"  Elapsed: {elapsed:.2f}s  (serial would be ~0.40s)")
assert elapsed < 0.30, f"Should finish in ~2 batches × 50ms = 100ms, got {elapsed:.2f}s"
result_vals = {r["task_id"]: r["result"] for r in results if "result" in r}
for i in range(8):
    assert result_vals[f"t{i}"] == i*i
print("  ✓ Part 5 passed")

print("""
  INTERVIEW NOTES:
  • ThreadPoolExecutor is I/O-bound friendly. For CPU-bound tasks, use
    ProcessPoolExecutor (bypasses the GIL).
  • Futures preserve results AND exceptions — always check future.result()
    in a try/except.
  • 'with' statement ensures the pool is properly shut down (waits for
    all submitted tasks to finish before exiting).
  • Real job queues (Celery, Rq, Sidekiq) add: persistent storage,
    worker discovery, dead-letter queues, and metrics.
""")
