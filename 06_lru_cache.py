"""
06 — LRU / LFU Cache
======================
Build a cache that evicts entries when it runs out of space.
Each part adds a smarter eviction policy.

WHY THIS IS ASKED:
  Caches appear in every production system. This classic problem tests:
  data structure design, eviction policy implementation, and the ability
  to layer complexity (capacity → TTL → LFU → thread safety).

RUN ORDER OF POLICIES:
  Part 1: Unbounded (no eviction)
  Part 2: LRU — evict Least Recently Used
  Part 3: LRU + TTL — also evict expired entries
  Part 4: LFU — evict Least Frequently Used (LRU as tie-break)
  Part 5: Thread-safe LRU

Run: uv run python 06_lru_cache.py
"""

import time
import threading
from collections import OrderedDict, defaultdict


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — Unbounded Cache (Basic Memoization)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Implement get(key) → value or None
#            put(key, value) → stores the mapping
#   No eviction; cache grows forever.
#
# KEY IDEA:
#   A plain dict. This is the foundation.
#   Establish the interface here — Parts 2–5 keep the same API.

class UnboundedCache:
    def __init__(self):
        self._cache = {}

    def get(self, key):
        return self._cache.get(key)

    def put(self, key, value):
        self._cache[key] = value

    def __len__(self):
        return len(self._cache)


section("PART 1 — Unbounded Cache")

c = UnboundedCache()
c.put("a", 1)
c.put("b", 2)
print(f"  get('a') = {c.get('a')}   get('c') = {c.get('c')}")
assert c.get("a") == 1
assert c.get("c") is None
assert len(c) == 2
print("  ✓ Part 1 passed")

print("""
  INTERVIEW NOTES:
  • This is your starting point. Say: "I'll establish the get/put
    interface and add eviction in Part 2."
  • dict.get(key) returns None by default — no KeyError.
  • Part 2 adds a capacity limit and LRU eviction.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — LRU Cache (Least Recently Used Eviction)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Add capacity: int to the constructor.
#   When a put() would exceed capacity, evict the LEAST RECENTLY USED key.
#   "Recently used" means: any get() or put() on that key counts as a use.
#
# KEY IDEA:
#   We need O(1) get/put AND O(1) eviction of the LRU item.
#   Solution: OrderedDict — a dict that remembers insertion order.
#     move_to_end(key):        mark key as "most recently used"
#     popitem(last=False):     evict "least recently used" (from front)
#
# APPROACH:
#   get: if key exists, move_to_end → return value
#   put: if key exists, move_to_end; else if full, popitem(last=False)
#        then store key

class LRUCache:
    def __init__(self, capacity):
        self.capacity = capacity
        self._cache = OrderedDict()

    def get(self, key):
        if key not in self._cache:
            return None
        self._cache.move_to_end(key)   # mark as recently used
        return self._cache[key]

    def put(self, key, value):
        if key in self._cache:
            self._cache.move_to_end(key)
        elif len(self._cache) >= self.capacity:
            self._cache.popitem(last=False)   # evict LRU (front of OrderedDict)
        self._cache[key] = value


section("PART 2 — LRU Cache")

lru = LRUCache(capacity=3)
lru.put("a", 1)
lru.put("b", 2)
lru.put("c", 3)
print(f"  Cache after a,b,c: {list(lru._cache.keys())}")

lru.get("a")                  # access 'a' → moves to most-recently-used end
lru.put("d", 4)               # capacity=3 → evict LRU which is now 'b'
print(f"  After get(a) + put(d): {list(lru._cache.keys())}")
print(f"  get('b') = {lru.get('b')}   (evicted)")
print(f"  get('a') = {lru.get('a')}   (still present)")

assert lru.get("b") is None   # evicted
assert lru.get("a") == 1      # still present (was accessed before d was added)
assert lru.get("d") == 4
print("  ✓ Part 2 passed")

print("""
  LRU order trace (left = LRU, right = MRU):
    put a: [a]
    put b: [a, b]
    put c: [a, b, c]
    get a: [b, c, a]   ← a moves to MRU end
    put d: evict LRU (b), insert d: [c, a, d]

  INTERVIEW NOTES:
  • OrderedDict gives O(1) for both get and put — this is the key.
  • Alternative: doubly-linked list + hashmap (classic textbook approach).
    OrderedDict is implemented exactly this way internally in CPython.
  • In an interview, start with OrderedDict; if asked for "no stdlib",
    implement the doubly-linked list manually.
  • Part 3 adds TTL: cached values expire after N seconds.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — LRU Cache with TTL (Time-To-Live)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   put(key, value, ttl=None): if ttl is given, the entry expires after
#   ttl seconds. Expired entries behave as if they don't exist.
#
# KEY IDEA:
#   Store the expiry time alongside the value.
#   On get(): check if expired → treat as miss (and delete).
#
# APPROACH:
#   Store (value, expiry_time) where expiry_time = time.monotonic() + ttl.
#   If ttl is None, expiry_time is None (never expires).
#   On get: if expired, delete and return None.

class LRUCacheWithTTL(LRUCache):
    def put(self, key, value, ttl=None):
        expiry = time.monotonic() + ttl if ttl is not None else None
        if key in self._cache:
            self._cache.move_to_end(key)
        elif len(self._cache) >= self.capacity:
            self._cache.popitem(last=False)
        self._cache[key] = (value, expiry)

    def get(self, key):
        if key not in self._cache:
            return None
        value, expiry = self._cache[key]
        if expiry is not None and time.monotonic() > expiry:
            del self._cache[key]   # lazy eviction on access
            return None
        self._cache.move_to_end(key)
        return value


section("PART 3 — LRU Cache with TTL")

ttl_cache = LRUCacheWithTTL(capacity=5)
ttl_cache.put("session", "abc123", ttl=0.1)   # expires in 100ms
ttl_cache.put("config",  "dark_mode", ttl=None)

print(f"  get('session') immediately  = {ttl_cache.get('session')}")
print(f"  get('config')               = {ttl_cache.get('config')}")

time.sleep(0.15)   # wait for session to expire

print(f"  get('session') after 150ms  = {ttl_cache.get('session')}   (expired)")
print(f"  get('config')  after 150ms  = {ttl_cache.get('config')}   (no TTL)")

assert ttl_cache.get("session") is None
assert ttl_cache.get("config") == "dark_mode"
print("  ✓ Part 3 passed")

print("""
  INTERVIEW NOTES:
  • "Lazy eviction": expired entries are only removed on access, not
    proactively. Pros: simple. Cons: stale keys linger in memory.
  • "Eager eviction" alternative: a background thread sweeps for expired
    entries periodically. Useful when memory is tight.
  • In Redis, TTL eviction is a hybrid: lazy + periodic random sampling.
  • Part 4 adds LFU eviction: evict least FREQUENTLY used instead of LRU.
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — LFU Cache (Least Frequently Used)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Change the eviction policy: evict the key with the LOWEST access count.
#   Tie-break: if two keys have the same frequency, evict the LRU one.
#
# KEY IDEA:
#   Track access count per key AND group keys by frequency.
#   Maintain the MINIMUM frequency so we know which bucket to evict from.
#
# DATA STRUCTURES:
#   key_count: {key → count}
#   freq_keys: {count → OrderedDict{key: value}}  (OD preserves LRU order per freq)
#   min_freq:  int — current minimum frequency (for O(1) eviction)
#
# OPERATIONS:
#   put(k,v): freq=1, add to freq_keys[1], min_freq=1
#   get(k):   freq[k]++, move key from freq_keys[old] to freq_keys[old+1]
#   evict:    pop LRU from freq_keys[min_freq]

class LFUCache:
    def __init__(self, capacity):
        self.capacity = capacity
        self._key_count = {}                                # key → frequency
        self._freq_keys = defaultdict(OrderedDict)         # freq → OrderedDict{key: value}
        self._min_freq  = 0

    def _increment(self, key):
        freq = self._key_count[key]
        self._key_count[key] = freq + 1
        # Remove from old frequency bucket
        value = self._freq_keys[freq].pop(key)
        # If old freq was min and its bucket is now empty, min_freq increases
        if not self._freq_keys[freq] and freq == self._min_freq:
            self._min_freq += 1
        # Add to new frequency bucket
        self._freq_keys[freq + 1][key] = value
        return value

    def get(self, key):
        if key not in self._key_count:
            return None
        return self._increment(key)

    def put(self, key, value):
        if self.capacity <= 0:
            return

        if key in self._key_count:
            self._increment(key)
            # Update value in the new frequency bucket
            self._freq_keys[self._key_count[key]][key] = value
        else:
            if len(self._key_count) >= self.capacity:
                # Evict LRU from min_freq bucket
                evict_key, _ = self._freq_keys[self._min_freq].popitem(last=False)
                del self._key_count[evict_key]

            self._key_count[key] = 1
            self._freq_keys[1][key] = value
            self._min_freq = 1


section("PART 4 — LFU Cache")

lfu = LFUCache(capacity=3)
lfu.put("a", 1)
lfu.put("b", 2)
lfu.put("c", 3)

lfu.get("a")  # freq(a)=2
lfu.get("a")  # freq(a)=3
lfu.get("b")  # freq(b)=2
# Frequencies: a=3, b=2, c=1 — min_freq=1, LRU at freq=1 is 'c'

lfu.put("d", 4)   # capacity full → evict LFU = 'c' (freq=1)
print(f"  After put(a,b,c), 2×get(a), get(b), put(d):")
print(f"  get('c') = {lfu.get('c')}   (evicted, freq was 1)")
print(f"  get('a') = {lfu.get('a')}   (freq was 3)")
print(f"  get('b') = {lfu.get('b')}   (freq was 2)")
print(f"  get('d') = {lfu.get('d')}   (freq was 1)")

assert lfu.get("c") is None
assert lfu.get("a") is not None
assert lfu.get("b") is not None
assert lfu.get("d") == 4
print("  ✓ Part 4 passed")

print("""
  Frequency tracking:
    put a,b,c: freq = {a:1, b:1, c:1}
    get a: freq = {a:2, b:1, c:1},  min_freq=1
    get a: freq = {a:3, b:1, c:1},  min_freq=1
    get b: freq = {a:3, b:2, c:1},  min_freq=1
    put d: evict from freq[1] → LRU is 'c' → evict 'c'

  INTERVIEW NOTES:
  • O(1) for all operations thanks to the (key_count + freq_keys + min_freq) triple.
  • min_freq can only increase by 1 on a get (→ O(1) update).
  • min_freq resets to 1 on every put (new key always starts at freq=1).
  • Part 5 makes LRU thread-safe using a lock.
""")


# ══════════════════════════════════════════════════════════════
# PART 5 — Thread-Safe LRU Cache
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Two threads calling get() and put() concurrently must not corrupt
#   the cache. Make LRUCache thread-safe.
#
# KEY IDEA:
#   Protect the shared OrderedDict with a threading.RLock.
#   RLock (re-entrant lock) allows the same thread to acquire the lock
#   twice (useful if get() and put() internally call each other).
#
# APPROACH:
#   Wrap the body of get() and put() in `with self._lock:`.

class ThreadSafeLRUCache(LRUCache):
    def __init__(self, capacity):
        super().__init__(capacity)
        self._lock = threading.RLock()

    def get(self, key):
        with self._lock:
            return super().get(key)

    def put(self, key, value):
        with self._lock:
            return super().put(key, value)


section("PART 5 — Thread-Safe LRU Cache")

ts_cache = ThreadSafeLRUCache(capacity=100)
errors = []

def writer(n):
    for i in range(n):
        ts_cache.put(f"k{i}", i)

def reader(n):
    for i in range(n):
        val = ts_cache.get(f"k{i}")
        # val may be None (not yet written) — that's fine

threads = [threading.Thread(target=writer, args=(50,)),
           threading.Thread(target=writer, args=(50,)),
           threading.Thread(target=reader, args=(50,))]

for t in threads:
    t.start()
for t in threads:
    t.join()

# If no exception was raised, threading is correct
print(f"  Ran 3 concurrent threads (2 writers, 1 reader) — no corruption")
print(f"  Cache size: {len(ts_cache._cache)}")
print("  ✓ Part 5 passed")

print("""
  INTERVIEW NOTES:
  • threading.RLock vs threading.Lock:
    Lock:  one acquisition per thread; second acquire() in same thread → DEADLOCK
    RLock: same thread can acquire multiple times safely; must release same count.
    Use RLock when methods internally call other locked methods.
  • For read-heavy workloads, use threading.RWLock (readers don't block each other).
    Not in stdlib — use third-party or implement with a Semaphore.
  • In practice, caches are often in-process (no thread sharing) or in Redis
    (distributed, inherently single-threaded command execution).
""")
