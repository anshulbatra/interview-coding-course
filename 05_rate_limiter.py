"""
05 — API Rate Limiter
======================
Build a rate limiter that controls how many requests a key (user/IP)
can make within a time window. Each part adds realism.

WHY THIS IS ASKED:
  Rate limiting is a core backend primitive at Stripe, Rippling, and any
  API company. It tests: sliding window algorithms, deque/sorted list
  data structures, and the difference between checking vs. recording.

KEY CONCEPTS BEFORE STARTING:
  Fixed window:   count requests in fixed buckets [0-10], [10-20], ...
                  Simple but has a boundary exploit (burst at window edge).
  Sliding window: count requests in a rolling window [t-W, t].
                  More accurate. We implement this approach.

Run: uv run python 05_rate_limiter.py
"""

from collections import defaultdict, deque
from bisect import insort, bisect_left


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — Sliding Window Rate Limiter
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Implement a class with:
#     hit(key, timestamp)     → records a request (no return value)
#     allowed(key, timestamp) → True if fewer than max_requests hits exist
#                               in the window [timestamp - window_seconds, timestamp]
#                               Does NOT record.
#
# KEY IDEA:
#   Maintain a deque of timestamps per key.
#   Before checking or recording, evict timestamps outside the window.
#   "Sliding window log" — exact count, no bucket approximation.
#
# APPROACH:
#   For each key, store a deque of recorded timestamps.
#   _evict(key, timestamp): pop from the LEFT while timestamps[0] < timestamp - window
#   hit: evict expired, then append.
#   allowed: evict expired, count remaining, compare to max_requests.

class RateLimiter:
    def __init__(self, max_requests, window_seconds):
        self.max_requests   = max_requests
        self.window_seconds = window_seconds
        self._hits = defaultdict(deque)   # key → deque of timestamps

    def _evict_expired(self, key, timestamp):
        """Remove timestamps that are outside the current window."""
        window = self._hits[key]
        cutoff = timestamp - self.window_seconds
        while window and window[0] < cutoff:
            window.popleft()

    def hit(self, key, timestamp):
        """Record a request. Always succeeds."""
        self._evict_expired(key, timestamp)
        self._hits[key].append(timestamp)

    def allowed(self, key, timestamp):
        """Check if a new request would be within the limit. Does not record."""
        self._evict_expired(key, timestamp)
        return len(self._hits[key]) < self.max_requests


section("PART 1 — Sliding Window Rate Limiter")

# Demo — print state step by step
limiter_demo = RateLimiter(max_requests=3, window_seconds=10)
limiter_demo.hit("u1", 1)
limiter_demo.hit("u1", 2)
print(f"  after 2 hits at t=1,2: allowed(t=3)  = {limiter_demo.allowed('u1', 3)}")
limiter_demo.hit("u1", 3)
print(f"  after 3 hits at t=1,2,3: allowed(t=4) = {limiter_demo.allowed('u1', 4)}")
print(f"  at t=12 (window shifts): allowed(t=12) = {limiter_demo.allowed('u1', 12)}")

# Assertions — fresh limiter so state is predictable
limiter = RateLimiter(max_requests=3, window_seconds=10)
limiter.hit("u1", 1)
limiter.hit("u1", 2)
assert limiter.allowed("u1", 3) == True, "2 hits < 3 max → should be allowed"
limiter.hit("u1", 3)
assert limiter.allowed("u1", 4) == False, "3 hits == 3 max → should be denied"
assert limiter.allowed("u1", 12) == True, "hits at 1,2,3 all < cutoff 2 → should be allowed"
print("  ✓ Part 1 passed")

print("""
  How the sliding window works at t=12, window=10:
    Cutoff = 12 - 10 = 2. Evict timestamps < 2: evict t=1.
    Remaining: [2, 3]. Count = 2 < 3 → allowed.

  At t=4 after 3 hits [1,2,3]:
    Cutoff = 4 - 10 = -6. Nothing evicted.
    Count = 3 == max_requests → NOT allowed.

  INTERVIEW NOTES:
  • Time/Space: O(max_requests) per key — deque is bounded by window size.
  • "Allowed" does NOT record — it's a read-only check. This distinction
    matters: you might check without consuming a token (e.g. dry-run mode).
  • Part 2 combines check-and-record into one atomic operation.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — Allow-And-Record (Atomic Check + Hit)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Add allow_request(key, timestamp):
#     If the request would be allowed, RECORD it and return True.
#     If not allowed, return False (do not record).
#
# KEY IDEA:
#   "Check and commit" — atomically combine allowed() check with hit().
#   This is the common real-world pattern: you want to either allow AND
#   charge the token, or deny and not charge.

class RateLimiterV2(RateLimiter):
    def allow_request(self, key, timestamp):
        """Attempt the request: record + return True if allowed, else False."""
        if self.allowed(key, timestamp):
            self.hit(key, timestamp)
            return True
        return False


section("PART 2 — Allow-And-Record")

limiter2 = RateLimiterV2(max_requests=2, window_seconds=10)
r1 = limiter2.allow_request("u1", 1)
r2 = limiter2.allow_request("u1", 2)
r3 = limiter2.allow_request("u1", 3)
print(f"  allow_request('u1', 1) = {r1}")   # True
print(f"  allow_request('u1', 2) = {r2}")   # True
print(f"  allow_request('u1', 3) = {r3}")   # False (2 == max)

assert r1 == True
assert r2 == True
assert r3 == False
print("  ✓ Part 2 passed")

print("""
  INTERVIEW NOTES:
  • In a real distributed system this needs to be atomic (e.g., Redis
    INCR + EXPIRE). In a single-process Python system, it's fine as is.
  • Notice: allowed() already evicts expired entries. Calling it first
    and then hit() would double-evict — harmless but slightly wasteful.
    Alternative: combine into one method to avoid double work.
  • Part 3 handles out-of-order timestamps.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Out-of-Order Timestamps
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Requests may arrive with timestamps that are NOT in increasing order
#   (e.g., network delay, retries). The window check must still be correct.
#
# KEY IDEA:
#   A deque only works for ordered insertion. With out-of-order timestamps,
#   we need a SORTED list. Use a sorted list + bisect for O(log n) operations.
#
# APPROACH:
#   Replace deque with a sorted list.
#   hit:     insort(sorted_list, timestamp)  — O(n) insert but O(log n) find
#   _evict:  remove elements from the left that are < cutoff (still O(n) worst)
#   allowed: bisect_left to find the first timestamp >= cutoff, count remainder
#
# NOTE ON COMPLEXITY:
#   insort is O(n) due to list shift. For large n, use a sorted container
#   like SortedList from sortedcontainers. Mention this in the interview.

class RateLimiterV3:
    def __init__(self, max_requests, window_seconds):
        self.max_requests   = max_requests
        self.window_seconds = window_seconds
        self._hits = defaultdict(list)   # key → SORTED list of timestamps

    def _window_count(self, key, timestamp):
        """Count hits in [timestamp - window_seconds, timestamp]."""
        sorted_ts = self._hits[key]
        cutoff = timestamp - self.window_seconds
        # bisect_left: first index with value >= cutoff
        first_valid = bisect_left(sorted_ts, cutoff)
        return len(sorted_ts) - first_valid

    def hit(self, key, timestamp):
        insort(self._hits[key], timestamp)   # maintain sorted order

    def allowed(self, key, timestamp):
        return self._window_count(key, timestamp) < self.max_requests

    def allow_request(self, key, timestamp):
        if self.allowed(key, timestamp):
            self.hit(key, timestamp)
            return True
        return False


section("PART 3 — Out-of-Order Timestamps")

limiter3 = RateLimiterV3(max_requests=2, window_seconds=10)
limiter3.hit("u1", 10)
limiter3.hit("u1", 5)   # out of order — arrives AFTER t=10
print(f"  After hits at t=10 and t=5 (out of order):")
print(f"  sorted timestamps: {limiter3._hits['u1']}")
print(f"  allowed at t=10: {limiter3.allowed('u1', 10)}")   # window [0,10]: both in → 2 == max → False
print(f"  allowed at t=20: {limiter3.allowed('u1', 20)}")   # window [10,20]: only t=10 → 1 < 2 → True

assert limiter3.allowed("u1", 10) == False
assert limiter3.allowed("u1", 20) == True
print("  ✓ Part 3 passed")

print("""
  Trace for allowed(t=10, window=10):
    cutoff = 10 - 10 = 0
    sorted timestamps: [5, 10]
    bisect_left([5,10], 0) = 0 → count = 2 - 0 = 2 == max_requests → False

  Trace for allowed(t=20, window=10):
    cutoff = 20 - 10 = 10
    sorted timestamps: [5, 10]
    bisect_left([5,10], 10) = 1 → count = 2 - 1 = 1 < 2 → True
    (t=5 is excluded because 5 < 10 = cutoff)

  INTERVIEW NOTES:
  • The window is inclusive on both ends: [cutoff, timestamp].
    bisect_left(arr, cutoff) finds the first index >= cutoff.
  • insort is O(n) due to list shifting. For a production system with
    heavy traffic, use sortedcontainers.SortedList for O(log n) inserts.
  • Part 4 gives different keys different rate limits.
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Per-Key Plans with Different Limits
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Different users are on different "plans" with different limits.
#   Example:
#     limits = {
#       "free": {"max_requests": 2, "window_seconds": 10},
#       "pro":  {"max_requests": 5, "window_seconds": 10},
#     }
#     key_to_plan = {"u1": "free", "u2": "pro"}
#   Use the plan's limits when checking/recording for a key.
#
# KEY IDEA:
#   The limiter itself doesn't store limits per key. Instead, look up
#   the key's plan → fetch that plan's config → instantiate or select
#   the right limiter for that plan.
#
# APPROACH:
#   Use one RateLimiterV3 per plan bucket. Route each key to its plan's
#   limiter. This avoids storing per-key config in every hit() call.

class MultiPlanRateLimiter:
    def __init__(self, limits, key_to_plan):
        self.key_to_plan = key_to_plan
        # One limiter per plan
        self._limiters = {
            plan: RateLimiterV3(cfg["max_requests"], cfg["window_seconds"])
            for plan, cfg in limits.items()
        }

    def _limiter_for(self, key):
        plan = self.key_to_plan.get(key, "free")
        return self._limiters[plan]

    def hit(self, key, timestamp):
        self._limiter_for(key).hit(key, timestamp)

    def allowed(self, key, timestamp):
        return self._limiter_for(key).allowed(key, timestamp)

    def allow_request(self, key, timestamp):
        return self._limiter_for(key).allow_request(key, timestamp)


section("PART 4 — Per-Key Plans with Different Limits")

limits = {
    "free": {"max_requests": 2, "window_seconds": 10},
    "pro":  {"max_requests": 5, "window_seconds": 10},
}
key_to_plan = {"u1": "free", "u2": "pro"}

ml = MultiPlanRateLimiter(limits, key_to_plan)

# u1 is on free plan (max 2)
ml.hit("u1", 1)
ml.hit("u1", 2)
print(f"  u1 (free, max=2): allowed at t=3 = {ml.allowed('u1', 3)}")   # False

# u2 is on pro plan (max 5)
for t in [1, 2, 3, 4]:
    ml.hit("u2", t)
print(f"  u2 (pro, max=5): allowed at t=5 = {ml.allowed('u2', 5)}")    # True (4 < 5)

assert ml.allowed("u1", 3) == False
assert ml.allowed("u2", 5) == True
print("  ✓ Part 4 passed")

print("""
  Design decision: one limiter per PLAN (not per user).
    → Scales well: 1M users on 3 plans = 3 limiters, each tracking
      all users in that plan.
    → Alternative: one limiter per user = 1M limiters. Wasteful.

  INTERVIEW NOTES:
  • In production, rate limiter state lives in Redis (atomic INCR + TTL).
    Python dicts only work for a single process/server.
  • Mention the Token Bucket algorithm as an alternative: instead of
    counting timestamps, refill tokens over time at a steady rate.
    Token bucket handles bursty traffic more gracefully.
  • FINAL SUMMARY — sliding window algorithm:
    O(max_requests) space per key.
    O(log n) check via bisect (Part 3+).
    O(n) insert via insort; O(log n) with SortedList.
""")
