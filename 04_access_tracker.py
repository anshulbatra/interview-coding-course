"""
04 — Document Access Tracker
==============================
Build a system that tracks which users have accessed which documents
with which actions. Access can be inherited from parent folders.
Later parts add timestamps and efficient lookup.

WHY THIS IS ASKED:
  Permission systems are fundamental in SaaS products (Rippling's
  RBAC, Google Drive, Notion). This tests: graph traversal, cycle
  detection, ordered sets, and binary search.

Run: uv run python 04_access_tracker.py
"""

from collections import defaultdict
from bisect import bisect_left


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — Direct Access
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Implement a tracker with three methods:
#     record_access(user_id, resource_id, action) → records the access
#     get_actions(user_id, resource_id) → unique actions in first-seen order
#     has_access(user_id, resource_id, action) → True/False
#
# KEY IDEA:
#   Store per-(user, resource) a set for uniqueness + list for ordering.
#   Python's dict-preserving insertion order makes an ordered set easy:
#   use a regular dict {action: None} — keys are unique + ordered.
#
# APPROACH:
#   Internal store: { (user_id, resource_id) → dict{action: None} }
#   record_access: add action to the dict.
#   get_actions: return list(dict.keys()).
#   has_access: check if action in dict.

class AccessTracker:
    def __init__(self):
        # (user_id, resource_id) → {action: None}  (ordered, unique)
        self._direct = defaultdict(dict)

    def record_access(self, user_id, resource_id, action):
        self._direct[(user_id, resource_id)][action] = None

    def get_actions(self, user_id, resource_id):
        return list(self._direct[(user_id, resource_id)].keys())

    def has_access(self, user_id, resource_id, action):
        return action in self._direct[(user_id, resource_id)]


section("PART 1 — Direct Access")

tracker = AccessTracker()
tracker.record_access("u1", "doc1", "read")
tracker.record_access("u1", "doc1", "write")
tracker.record_access("u1", "doc1", "read")   # duplicate — should not appear twice

print(f"  get_actions('u1','doc1')         = {tracker.get_actions('u1', 'doc1')}")
print(f"  has_access('u1','doc1','read')   = {tracker.has_access('u1', 'doc1', 'read')}")
print(f"  has_access('u1','doc1','delete') = {tracker.has_access('u1', 'doc1', 'delete')}")

assert tracker.get_actions("u1", "doc1") == ["read", "write"]
assert tracker.has_access("u1", "doc1", "read")  == True
assert tracker.has_access("u1", "doc1", "delete") == False
print("  ✓ Part 1 passed")

print("""
  INTERVIEW NOTES:
  • Using a dict {action: None} gives O(1) lookup AND insertion-order
    preservation (Python 3.7+). A set would give O(1) lookup but no order.
  • Duplicate 'read' is silently ignored because dict keys are unique.
  • Don't use a list + "if not in list" check — that's O(n) per insert.
  • Part 2 adds parent folders: access to a folder grants access to children.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — Parent Inheritance
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Add set_parent(child_resource_id, parent_resource_id).
#   A user has access to a resource if they have direct access OR access
#   to any ancestor resource. Parent links form a tree/forest.
#   Detect and REJECT cycles (raise ValueError).
#
# KEY IDEA:
#   Walk up the parent chain from the resource.
#   Check each ancestor for direct access.
#   Cycle detection: while setting parent, ensure the new parent is not
#   already a descendant of the child (which would create a cycle).
#
# APPROACH:
#   set_parent: walk UP from parent_id — if we reach child_id, it's a cycle.
#   has_access: walk UP from resource_id, check direct access at each node.

class AccessTrackerV2(AccessTracker):
    def __init__(self):
        super().__init__()
        self._parent = {}   # child_id → parent_id

    def _ancestors(self, resource_id):
        """Yield resource_id and all its ancestors."""
        visited = set()
        node = resource_id
        while node is not None:
            if node in visited:
                break
            visited.add(node)
            yield node
            node = self._parent.get(node)

    def set_parent(self, child_resource_id, parent_resource_id):
        # Cycle check: is child_resource_id already an ancestor of parent?
        for ancestor in self._ancestors(parent_resource_id):
            if ancestor == child_resource_id:
                raise ValueError(
                    f"Cycle detected: setting parent of '{child_resource_id}' "
                    f"to '{parent_resource_id}' would create a cycle."
                )
        self._parent[child_resource_id] = parent_resource_id

    def has_access(self, user_id, resource_id, action):
        # Check direct access on resource and all ancestors
        for node in self._ancestors(resource_id):
            if action in self._direct[(user_id, node)]:
                return True
        return False

    def get_actions(self, user_id, resource_id):
        # Aggregate unique actions from resource and all ancestors
        seen = dict()
        for node in self._ancestors(resource_id):
            for action in self._direct[(user_id, node)].keys():
                seen.setdefault(action, None)
        return list(seen.keys())


section("PART 2 — Parent Inheritance")

tracker2 = AccessTrackerV2()
tracker2.record_access("u1", "folder1", "read")
tracker2.set_parent("doc1", "folder1")

print(f"  u1 has direct access to folder1 (read)")
print(f"  doc1's parent = folder1")
print(f"  has_access('u1','doc1','read')  = {tracker2.has_access('u1', 'doc1', 'read')}")
print(f"  has_access('u1','doc1','write') = {tracker2.has_access('u1', 'doc1', 'write')}")

assert tracker2.has_access("u1", "doc1", "read")  == True
assert tracker2.has_access("u1", "doc1", "write") == False

# Test deeper hierarchy
tracker2.record_access("u2", "root", "write")
tracker2.set_parent("folder1", "root")
print(f"  u2 has write on root. root → folder1 → doc1.")
print(f"  has_access('u2','doc1','write') = {tracker2.has_access('u2', 'doc1', 'write')}")
assert tracker2.has_access("u2", "doc1", "write") == True

# Test cycle detection
try:
    tracker2.set_parent("root", "doc1")   # doc1 is a descendant of root → cycle!
    print("  FAIL: should have raised ValueError")
except ValueError as e:
    print(f"  Cycle correctly rejected: {e}")

print("  ✓ Part 2 passed")

print("""
  INTERVIEW NOTES:
  • The ancestor walk is O(depth). For a balanced tree that's O(log n),
    but worst case (linked list of parents) is O(n).
  • Cycle detection by walking ancestors is O(depth²) during set_parent.
    A faster approach stores all descendants in a set, but O(depth) is
    fine for most interview purposes — mention the trade-off.
  • get_actions now merges actions from all ancestors — dict.setdefault
    preserves first-seen order (resource before ancestor).
  • Part 3 adds timestamps to each access event.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Timestamped Access
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   record_access now takes a timestamp argument.
#   Add has_access_since(user_id, resource_id, action, timestamp):
#     Returns True if the user has that action on the resource (or any
#     ancestor) with a timestamp >= the given timestamp.
#
# KEY IDEA:
#   Store multiple timestamps per (user, resource, action).
#   has_access_since: check if any stored timestamp >= query timestamp.
#
# APPROACH:
#   New store: { (user_id, resource_id, action) → [timestamp, ...] }
#   has_access_since: for each ancestor, check if any timestamp in the
#   list is >= the query timestamp.
#   Optimization hint (Part 4): if timestamps are always appended in
#   increasing order, we can use binary search.

class AccessTrackerV3(AccessTrackerV2):
    def __init__(self):
        super().__init__()
        # (user_id, resource_id, action) → list of timestamps
        self._timestamps = defaultdict(list)

    def record_access(self, user_id, resource_id, action, timestamp=None):
        self._direct[(user_id, resource_id)][action] = None
        if timestamp is not None:
            self._timestamps[(user_id, resource_id, action)].append(timestamp)

    def has_access_since(self, user_id, resource_id, action, since_timestamp):
        for node in self._ancestors(resource_id):
            timestamps = self._timestamps[(user_id, node, action)]
            # Check if ANY timestamp is >= since_timestamp
            if any(t >= since_timestamp for t in timestamps):
                return True
        return False


section("PART 3 — Timestamped Access")

tracker3 = AccessTrackerV3()
tracker3.set_parent("doc1", "folder1")
tracker3.record_access("u1", "folder1", "read", timestamp=10)

print(f"  u1 accessed folder1 with 'read' at t=10. doc1 is child of folder1.")
print(f"  has_access_since('u1','doc1','read', 5)  = {tracker3.has_access_since('u1','doc1','read', 5)}")
print(f"  has_access_since('u1','doc1','read', 10) = {tracker3.has_access_since('u1','doc1','read', 10)}")
print(f"  has_access_since('u1','doc1','read', 20) = {tracker3.has_access_since('u1','doc1','read', 20)}")

assert tracker3.has_access_since("u1", "doc1", "read", 5)  == True
assert tracker3.has_access_since("u1", "doc1", "read", 10) == True
assert tracker3.has_access_since("u1", "doc1", "read", 20) == False

# Multiple timestamps
tracker3.record_access("u1", "folder1", "read", timestamp=25)
print(f"  After adding t=25: has_access_since(20) = {tracker3.has_access_since('u1','doc1','read', 20)}")
assert tracker3.has_access_since("u1", "doc1", "read", 20) == True

print("  ✓ Part 3 passed")

print("""
  INTERVIEW NOTES:
  • any(t >= since for t in timestamps) is O(n) per (user, resource, action).
  • If timestamps are always appended in increasing order (Part 4 hint),
    we only need to check the LAST timestamp: timestamps[-1] >= since.
    But that only works if we want "most recent access" — if there could
    be deletions or revocations, we'd need to store (timestamp, action)
    with a "revoke" flag. Mention these trade-offs.
  • Part 4 uses binary search when timestamps are in sorted order.
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Binary Search for Efficient Timestamp Queries
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Timestamps are always inserted in NON-DECREASING order for each
#   (user, resource, action) tuple.
#   Optimize has_access_since to use binary search instead of linear scan.
#
# KEY IDEA:
#   If [t1, t2, t3, ...] is sorted, then "any t >= since_timestamp" is
#   equivalent to: the LAST element is >= since_timestamp.
#   More generally: bisect_left(timestamps, since_timestamp) < len(timestamps)
#   tells us if there exists at least one t >= since_timestamp.
#
# WHY bisect_left?
#   bisect_left(arr, x) returns the index of the FIRST element >= x.
#   If that index == len(arr), all elements are < x → no match.
#   If that index < len(arr), there is at least one element >= x.
#
# APPROACH:
#   Replace `any(t >= ts for t in ...)` with bisect_left check.

class AccessTrackerV4(AccessTrackerV3):
    def has_access_since(self, user_id, resource_id, action, since_timestamp):
        for node in self._ancestors(resource_id):
            timestamps = self._timestamps[(user_id, node, action)]
            if not timestamps:
                continue
            # bisect_left returns index of first element >= since_timestamp
            idx = bisect_left(timestamps, since_timestamp)
            if idx < len(timestamps):   # there exists a t >= since_timestamp
                return True
        return False


section("PART 4 — Binary Search Optimization")

tracker4 = AccessTrackerV4()
tracker4.set_parent("doc1", "folder1")
# Insert timestamps in increasing order
for t in [5, 10, 15, 20, 25]:
    tracker4.record_access("u1", "folder1", "read", timestamp=t)

print(f"  Timestamps stored: [5, 10, 15, 20, 25]")
print(f"  has_access_since(12) = {tracker4.has_access_since('u1','doc1','read', 12)}")
print(f"  has_access_since(25) = {tracker4.has_access_since('u1','doc1','read', 25)}")
print(f"  has_access_since(26) = {tracker4.has_access_since('u1','doc1','read', 26)}")

assert tracker4.has_access_since("u1", "doc1", "read", 12) == True
assert tracker4.has_access_since("u1", "doc1", "read", 25) == True
assert tracker4.has_access_since("u1", "doc1", "read", 26) == False
print("  ✓ Part 4 passed")

print("""
  How bisect_left works here:
    timestamps = [5, 10, 15, 20, 25]
    bisect_left(timestamps, 12) → 2  (first index with value >= 12 is index 2: value 15)
    2 < 5 → True ✓

    bisect_left(timestamps, 26) → 5  (all values < 26)
    5 < 5 → False → no match ✓

  Complexity improvement:
    Part 3: O(n) per (user, resource, action) query
    Part 4: O(log n) per query

  INTERVIEW NOTES:
  • This is the classic "is there an element in a sorted array >= X?"
    pattern, solved with bisect_left.
  • The PRECONDITION "timestamps always inserted in increasing order" is
    crucial. Always call it out: "I'm assuming timestamps arrive in order."
  • If timestamps can be out of order, use bisect.insort() on insert to
    maintain the sorted invariant (costs O(n) per insert, but O(log n) query).
  • FULL SYSTEM SUMMARY:
    Part 1: direct access dict
    Part 2: parent graph + cycle detection
    Part 3: timestamped events
    Part 4: binary search on sorted timestamps
""")
