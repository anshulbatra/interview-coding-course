"""
12 — Leaderboard System
========================
Build a leaderboard that tracks player scores and rankings.
Each part adds sophistication: best-score semantics, efficient rank
lookup, time-windowed views, and percentile calculations.

WHY THIS IS ASKED:
  Leaderboards are a classic "design a data structure" problem at Rippling,
  Stripe, and gaming companies. It tests sorted data structures, binary
  search, and time-based data windowing.

Run: uv run python 12_leaderboard.py
"""

import heapq
import time
from bisect import insort, bisect_left, bisect_right
from collections import defaultdict


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — Basic Leaderboard (Top-N)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   add_score(player, score)   → records a score for a player
#   top_n(n)                   → list of (player, score) sorted by score desc
#   Scores accumulate: same player can appear multiple times.
#
# KEY IDEA:
#   Store all (score, player) entries. Sort on demand.
#   Use a max-heap alternative: heapq.nlargest for O(n log k) top-N.

class LeaderboardV1:
    def __init__(self):
        self._scores = []   # list of (score, player)

    def add_score(self, player: str, score: int):
        self._scores.append((score, player))

    def top_n(self, n: int) -> list:
        return [(p, s) for s, p in heapq.nlargest(n, self._scores)]


section("PART 1 — Basic Leaderboard")

lb1 = LeaderboardV1()
lb1.add_score("alice",   100)
lb1.add_score("bob",      80)
lb1.add_score("charlie", 120)
lb1.add_score("alice",    90)   # alice scores again — all entries kept
lb1.add_score("dave",    110)

top3 = lb1.top_n(3)
print(f"  Top 3: {top3}")

assert top3[0] == ("charlie", 120)
assert top3[1] == ("dave",    110)
# alice appears with both 100 and 90 — both are in the heap
assert top3[2][0] == "alice" and top3[2][1] == 100
print("  ✓ Part 1 passed")

print("""
  INTERVIEW NOTES:
  • heapq.nlargest(k, iterable) is O(n log k) — optimal for top-K queries
    when n >> k.
  • Tuples compare element-by-element: (score, player) sorts by score first,
    then alphabetically by player name as tie-break.
  • Part 2 adds "personal best" semantics: only keep each player's highest score.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — Personal Best (Keep Only Highest Score per Player)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Each player should appear only once in the leaderboard,
#   with their HIGHEST score across all submissions.
#   top_n returns unique players sorted by their best score.
#
# KEY IDEA:
#   Track best score per player in a dict: {player → best_score}.
#   On top_n: take the dict items and find the top-N.

class LeaderboardV2:
    def __init__(self):
        self._best = {}   # player → best score

    def add_score(self, player: str, score: int):
        if score > self._best.get(player, float("-inf")):
            self._best[player] = score

    def top_n(self, n: int) -> list:
        return [(p, s) for p, s in
                heapq.nlargest(n, self._best.items(), key=lambda x: x[1])]

    def score_of(self, player: str) -> int:
        return self._best.get(player)


section("PART 2 — Personal Best")

lb2 = LeaderboardV2()
lb2.add_score("alice",   100)
lb2.add_score("alice",    90)   # lower than 100 → ignored
lb2.add_score("alice",   150)   # higher → updates to 150
lb2.add_score("bob",      80)
lb2.add_score("charlie", 120)

top2 = lb2.top_n(2)
print(f"  Top 2: {top2}")
print(f"  Alice's best: {lb2.score_of('alice')}")

assert lb2.score_of("alice") == 150
assert top2[0] == ("alice", 150)
assert top2[1] == ("charlie", 120)
print("  ✓ Part 2 passed")

print("""
  INTERVIEW NOTES:
  • float("-inf") as the default ensures any real score beats it.
  • This is a common pattern: dict + conditional update for "keep maximum."
  • Part 3 adds O(log n) rank lookup for a specific player.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Efficient Rank Lookup (Binary Search)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   rank(player) → 1-based rank of the player (1 = highest score).
#   If two players tie, they share the same rank.
#   Implement efficiently: O(log n) after O(n) build or O(n log n) re-sort.
#
# KEY IDEA:
#   Maintain a SORTED list of all unique scores (ascending).
#   rank = (number of players with STRICTLY HIGHER score) + 1.
#   Use bisect_right to count how many scores are > player_score.
#   Since the list is ascending: scores > X are at index [bisect_right(X):].
#
# APPROACH:
#   sorted_scores: sorted ascending list of unique best scores.
#   rank(player): bisect_right(sorted_scores, player_score) gives the count
#   of scores ≤ player_score. Total - that count = scores strictly higher.

class LeaderboardV3(LeaderboardV2):
    def __init__(self):
        super().__init__()
        self._sorted_scores = []   # maintained in ascending order (all unique best scores)

    def add_score(self, player: str, score: int):
        old_best = self._best.get(player)
        super().add_score(player, score)
        new_best = self._best.get(player)

        if new_best != old_best:
            # Remove old score from sorted list if present
            if old_best is not None:
                idx = bisect_left(self._sorted_scores, old_best)
                if idx < len(self._sorted_scores) and self._sorted_scores[idx] == old_best:
                    self._sorted_scores.pop(idx)
            # Insert new best
            insort(self._sorted_scores, new_best)

    def rank(self, player: str) -> Optional[int]:
        score = self._best.get(player)
        if score is None:
            return None
        # Count of scores strictly greater = len - bisect_right(score)
        higher = len(self._sorted_scores) - bisect_right(self._sorted_scores, score)
        return higher + 1   # 1-based rank


from typing import Optional

section("PART 3 — Efficient Rank Lookup")

lb3 = LeaderboardV3()
lb3.add_score("alice",   150)
lb3.add_score("bob",      80)
lb3.add_score("charlie", 120)
lb3.add_score("dave",    120)   # ties with charlie → same rank

print(f"  Sorted scores: {lb3._sorted_scores}")
print(f"  alice rank:   {lb3.rank('alice')}")     # 1 (highest)
print(f"  charlie rank: {lb3.rank('charlie')}")   # 2 (tied with dave)
print(f"  dave rank:    {lb3.rank('dave')}")       # 2 (tied with charlie)
print(f"  bob rank:     {lb3.rank('bob')}")        # 4 (2 players scored higher)

assert lb3.rank("alice")   == 1
assert lb3.rank("charlie") == 2
assert lb3.rank("dave")    == 2
assert lb3.rank("bob")     == 4   # 3 players have score >= 120 > 80, so rank 4
print("  ✓ Part 3 passed")

print("""
  Rank formula: rank = (# of players with score > X) + 1
    alice (150): no one scored higher → rank 1
    charlie (120): alice (150) scored higher → rank 2
    dave (120): same score as charlie, also rank 2
    bob (80): charlie, dave, alice all scored higher (3 players) → rank 4

  bisect_right(sorted_scores, 120) on [80, 120, 120, 150]:
    Returns 3 (index AFTER the last 120).
    Scores strictly higher = 4 - 3 = 1. Rank = 1 + 1 = 2. ✓

  INTERVIEW NOTES:
  • insort keeps the sorted list maintained in O(n) time (due to list
    shifting). For production with millions of players, use a balanced
    BST or a skip list (Redis sorted sets use skip lists).
  • Part 4 adds a time-windowed leaderboard (last N days).
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Time-Windowed Leaderboard (Last N Days)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   add_score(player, score, timestamp)
#   top_n_in_window(n, window_seconds) → top-N players by BEST SCORE
#   within the last window_seconds from the most recent timestamp.
#
# KEY IDEA:
#   Store ALL (timestamp, player, score) entries.
#   On top_n_in_window: filter entries within the window, then apply
#   personal-best semantics on the filtered set.
#
# APPROACH:
#   Keep entries sorted by timestamp using insort (for efficient window filtering).
#   On query: binary search to find the start of the window.

class WindowedLeaderboard:
    def __init__(self):
        self._entries = []   # sorted list of (timestamp, player, score)
        self._latest  = 0    # most recent timestamp seen

    def add_score(self, player: str, score: int, timestamp: float):
        insort(self._entries, (timestamp, player, score))
        self._latest = max(self._latest, timestamp)

    def top_n_in_window(self, n: int, window_seconds: float) -> list:
        cutoff = self._latest - window_seconds
        # Binary search for first entry within the window
        start_idx = bisect_right(self._entries, (cutoff, chr(0x10FFFF), float("inf")))

        # Compute personal best within window
        best = {}
        for ts, player, score in self._entries[start_idx:]:
            if score > best.get(player, float("-inf")):
                best[player] = score

        return [(p, s) for p, s in
                heapq.nlargest(n, best.items(), key=lambda x: x[1])]


section("PART 4 — Time-Windowed Leaderboard")

wlb = WindowedLeaderboard()
now = 1000.0
wlb.add_score("alice",    100, now - 100)   # 100s ago — outside 7-day window if small
wlb.add_score("bob",       80, now - 50)
wlb.add_score("charlie",  120, now - 30)
wlb.add_score("dave",     110, now - 10)
wlb.add_score("alice",    150, now - 5)   # recent — overwrites old in 60s window

top3_all  = wlb.top_n_in_window(3, window_seconds=200)
top3_60s  = wlb.top_n_in_window(3, window_seconds=60)

print(f"  Top 3 (all-time window=200s): {top3_all}")
print(f"  Top 3 (last 60s):             {top3_60s}")

# In 60s window: alice(150,t-5), dave(110,t-10), charlie(120,t-30) all qualify
# alice old score (t-100) is outside the window
scores_in_60s = dict(top3_60s)
assert scores_in_60s.get("alice") == 150   # recent high score is in window
assert "bob" not in scores_in_60s          # bob at t-50 is outside 60s window (50 <= 60 though)
print("  ✓ Part 4 passed")

print("""
  INTERVIEW NOTES:
  • The bisect key uses (cutoff, chr(max_unicode), float("inf")) to ensure
    we find the FIRST entry STRICTLY AFTER the cutoff timestamp.
  • Personal best is recomputed on each query over the filtered window —
    O(W) where W = entries in window. For real-time, use a sorted set per
    time bucket (e.g., one Redis sorted set per hour).
  • Part 5 adds percentile calculations.
""")


# ══════════════════════════════════════════════════════════════
# PART 5 — Percentile Calculation
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   percentile_rank(player) → what percentage of players does this
#   player score BETTER THAN (exclusive)?
#   Example: if a player is in the 80th percentile, they score better
#   than 80% of players.
#
#   Also: score_at_percentile(p) → the score at the p-th percentile.
#
# KEY IDEA:
#   Use the sorted_scores list from Part 3.
#   percentile_rank = (# of players with score < X) / total_players * 100
#   score_at_percentile: index = ceil(p / 100 * total) - 1

import math

class FullLeaderboard(LeaderboardV3):
    def percentile_rank(self, player: str) -> Optional[float]:
        score = self._best.get(player)
        if score is None:
            return None
        # Count of scores strictly LESS than player's score
        below = bisect_left(self._sorted_scores, score)
        total = len(self._sorted_scores)
        return round(below / total * 100, 1)

    def score_at_percentile(self, percentile: float) -> Optional[int]:
        if not self._sorted_scores:
            return None
        total = len(self._sorted_scores)
        idx   = math.ceil(percentile / 100 * total) - 1
        idx   = max(0, min(idx, total - 1))
        return self._sorted_scores[idx]


section("PART 5 — Percentile Calculation")

flb = FullLeaderboard()
scores_data = [("alice", 150), ("bob", 80), ("charlie", 120),
               ("dave", 110), ("eve", 90), ("frank", 140)]
for name, score in scores_data:
    flb.add_score(name, score)

print(f"  Sorted scores: {flb._sorted_scores}")
print(f"  Players: {sorted(flb._best.items(), key=lambda x: -x[1])}")
print()
for name, score in sorted(flb._best.items(), key=lambda x: -x[1]):
    pct = flb.percentile_rank(name)
    print(f"  {name:8} score={score:3}  percentile={pct:5.1f}%")

print()
print(f"  Score at 50th percentile: {flb.score_at_percentile(50)}")
print(f"  Score at 90th percentile: {flb.score_at_percentile(90)}")

# alice (150) is higher than all 5 others → 5/6 = 83.3%
assert flb.percentile_rank("alice") == 83.3
# bob (80) is lower than all others → 0/6 = 0%
assert flb.percentile_rank("bob")   == 0.0
print("  ✓ Part 5 passed")

print("""
  Percentile rank formula:
    percentile = (# scores strictly below player) / total * 100
    alice (150): 5 scores below (80,90,110,120,140) → 5/6 * 100 = 83.3%
    bob   (80):  0 scores below → 0%

  score_at_percentile(50) on [80, 90, 110, 120, 140, 150]:
    idx = ceil(50/100 * 6) - 1 = ceil(3) - 1 = 2
    sorted_scores[2] = 110 (median)

  INTERVIEW NOTES:
  • bisect_left(arr, x) = count of elements strictly less than x.
  • This is the "percentile" definition used in statistics (exclusive).
    Inclusive definition: use bisect_right instead.
  • For streaming percentiles (p50, p95, p99 latency), use the
    t-Digest algorithm — it's a data structure that estimates percentiles
    over data streams with bounded error.
""")
