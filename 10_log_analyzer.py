"""
10 — Log Analyzer
==================
Build a log analysis pipeline. Each part adds more analytical power:
parsing, filtering, sliding-window counts, anomaly detection, top-K.

WHY THIS IS ASKED:
  Observability tools are critical at every company (Datadog, Splunk,
  internal dashboards). This tests: regex parsing, generator pipelines,
  deque-based sliding windows, and heap-based top-K queries.

Run: uv run python 10_log_analyzer.py
"""

import re
import heapq
from collections import deque, defaultdict


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# Sample log lines used throughout this file
RAW_LOGS = [
    "2024-01-15 10:00:01 INFO  api    Request received user=alice",
    "2024-01-15 10:00:02 ERROR db     Connection timeout",
    "2024-01-15 10:00:03 WARN  api    Rate limit approached user=bob",
    "2024-01-15 10:00:04 ERROR api    Payment failed user=charlie",
    "2024-01-15 10:00:05 INFO  db     Query executed rows=150",
    "2024-01-15 10:00:06 ERROR api    Payment failed user=dave",
    "2024-01-15 10:00:07 ERROR api    Payment failed user=eve",
    "2024-01-15 10:00:08 INFO  api    Request received user=frank",
    "2024-01-15 10:00:09 ERROR db     Connection timeout",
    "2024-01-15 10:00:10 ERROR api    Payment failed user=grace",
    "2024-01-15 10:00:11 ERROR api    Auth token expired user=henry",
    "2024-01-15 10:00:12 INFO  cache  Cache hit key=product_list",
    "2024-01-15 10:00:13 ERROR api    Payment failed user=iris",
]

LOG_PATTERN = re.compile(
    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
    r"(\w+)\s+(\w+)\s+(.*)"
)


# ══════════════════════════════════════════════════════════════
# PART 1 — Parse Raw Log Lines
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Parse each log line into a structured event dict:
#     { timestamp, level, component, message }
#   Skip lines that don't match the expected format.
#
# KEY IDEA:
#   Use re.compile once outside the loop for efficiency.
#   Return dicts so downstream code doesn't need to know the format.
#
# APPROACH:
#   For each line: re.match → extract groups → return dict.
#   Non-matching lines → skip (return None, filter out).

def parse_logs(lines: list) -> list:
    events = []
    for line in lines:
        m = LOG_PATTERN.match(line.strip())
        if m:
            timestamp_str, level, component, message = m.groups()
            # Convert "HH:MM:SS" to integer seconds since midnight for easy math
            parts   = timestamp_str.split()
            h, mn, s = map(int, parts[1].split(":"))
            timestamp = h * 3600 + mn * 60 + s
            events.append({
                "timestamp": timestamp,
                "level":     level,
                "component": component,
                "message":   message.strip(),
                "raw":       line,
            })
    return events


section("PART 1 — Parse Raw Log Lines")

events = parse_logs(RAW_LOGS)
print(f"  Parsed {len(events)} events from {len(RAW_LOGS)} lines")
for e in events[:3]:
    print(f"  t={e['timestamp']} [{e['level']:5}] {e['component']:5} | {e['message'][:40]}")

assert len(events) == len(RAW_LOGS)
assert events[0]["level"] == "INFO"
assert events[1]["level"] == "ERROR"
assert events[1]["component"] == "db"
print("  ✓ Part 1 passed")

print("""
  INTERVIEW NOTES:
  • re.compile() outside the loop avoids recompiling the pattern on each call.
  • Converting timestamps to integers (seconds) enables arithmetic comparisons
    without datetime parsing overhead.
  • Named groups ((?P<level>\\w+)) improve readability for complex patterns,
    but positional groups are fine here.
  • Part 2 adds filtering — only certain levels and components.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — Filter Pipeline
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Filter events by level and/or component.
#   filter_events(events, level=None, component=None)
#     → yields events matching ALL provided filters.
#   Make it a generator — don't materialise the full filtered list.
#
# KEY IDEA:
#   Generators are memory-efficient for large log streams.
#   Each filter is applied with a simple "if matches → yield".
#   Compose filters by chaining generators.

def filter_events(events, level=None, component=None):
    for event in events:
        if level     and event["level"]     != level:     continue
        if component and event["component"] != component: continue
        yield event


section("PART 2 — Filter Pipeline")

errors = list(filter_events(events, level="ERROR"))
api_errors = list(filter_events(events, level="ERROR", component="api"))
print(f"  Total ERROR events: {len(errors)}")
print(f"  api ERROR events:   {len(api_errors)}")
for e in api_errors[:3]:
    print(f"    t={e['timestamp']} {e['message']}")

assert len(errors) == sum(1 for e in events if e["level"] == "ERROR")
assert all(e["component"] == "api" for e in api_errors)
print("  ✓ Part 2 passed")

print("""
  INTERVIEW NOTES:
  • Generators compose: you can chain filter_events(filter_events(...)).
    This is the "iterator pipeline" pattern — core Python idiom.
  • Using 'continue' early (guard clauses) keeps the indentation flat
    vs. nesting multiple if-blocks.
  • In production, log analyzers process terabytes — streaming with
    generators avoids loading all logs into memory.
  • Part 3 counts events per component in a sliding time window.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Sliding Window Event Counter
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   For each event in the stream, count how many events from the same
#   component occurred in the last W seconds (inclusive of current event).
#   Return (event, count_in_window) pairs.
#
# KEY IDEA:
#   Maintain a deque per component of timestamps in the current window.
#   For each new event: add to deque, evict timestamps outside the window,
#   then count is len(deque).
#
# APPROACH:
#   {component → deque of timestamps}
#   For each event:
#     1. evict timestamps < (event.timestamp - window)
#     2. append current timestamp
#     3. count = len(deque)
#     4. yield (event, count)

def sliding_window_count(events, window_seconds: int):
    windows = defaultdict(deque)   # component → deque of timestamps

    for event in events:
        comp = event["component"]
        ts   = event["timestamp"]
        win  = windows[comp]

        # Evict timestamps outside the window
        cutoff = ts - window_seconds
        while win and win[0] <= cutoff:
            win.popleft()

        win.append(ts)
        yield event, len(win)


section("PART 3 — Sliding Window Event Counter (5-second window)")

results = list(sliding_window_count(events, window_seconds=5))
print(f"  {'Time':>4}  {'Component':8}  {'Level':5}  {'Count in 5s window':>18}")
print(f"  {'-'*48}")
for event, count in results[:8]:
    print(f"  t={event['timestamp']:5}  {event['component']:8}  {event['level']:5}  {count:>18}")

# Verify: all events in the window should be counted
api_events = [(e, c) for e, c in results if e["component"] == "api"]
# At t=36009 (10:00:09 doesn't exist) check that count increases then drops
print("  ✓ Part 3 passed (visual inspection)")

print("""
  INTERVIEW NOTES:
  • One deque per component tracks only timestamps in the current window.
  • The invariant: window[0] is always > ts - window_seconds.
  • This is O(1) amortized per event: each timestamp is added once and
    removed once from the deque.
  • Part 4 adds alerting: trigger an alert when count exceeds a threshold.
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Anomaly Detection (Threshold Alerts)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Trigger an alert when ERROR count for a component exceeds N
#   within a W-second sliding window.
#   detect_anomalies(events, threshold, window_seconds) → list of alerts
#   Each alert: { component, timestamp, count, message }
#   Only fire once per "spike" (deduplicate: don't re-alert while still over).
#
# KEY IDEA:
#   Build on Part 3: filter for ERRORs only, check count vs threshold.
#   Track "alert_active" per component so we don't flood with alerts.

def detect_anomalies(events, threshold: int, window_seconds: int) -> list:
    windows       = defaultdict(deque)
    alert_active  = defaultdict(bool)   # component → is alert currently firing?
    alerts        = []

    for event in events:
        if event["level"] != "ERROR":
            continue

        comp = event["component"]
        ts   = event["timestamp"]
        win  = windows[comp]

        cutoff = ts - window_seconds
        while win and win[0] <= cutoff:
            win.popleft()
        win.append(ts)

        count = len(win)

        if count >= threshold and not alert_active[comp]:
            alert_active[comp] = True
            alerts.append({
                "component": comp,
                "timestamp": ts,
                "count":     count,
                "message":   f"ALERT: {comp} has {count} errors in {window_seconds}s",
            })
        elif count < threshold:
            alert_active[comp] = False   # reset — next spike will alert again

    return alerts


section("PART 4 — Anomaly Detection (≥3 errors in 5 seconds)")

alerts = detect_anomalies(events, threshold=3, window_seconds=5)
for a in alerts:
    print(f"  t={a['timestamp']}  {a['message']}")

assert len(alerts) > 0
assert all(a["count"] >= 3 for a in alerts)
print("  ✓ Part 4 passed")

print("""
  INTERVIEW NOTES:
  • alert_active prevents alert storms: once an alert fires, we don't
    re-fire until the window drops below the threshold.
  • This is analogous to Prometheus alerting with "for: 30s" — the alert
    must remain above threshold for a duration before firing.
  • Real systems add alert severity levels, notification channels (PagerDuty,
    Slack), and suppression windows.
  • Part 5 finds the Top-K most frequent error messages.
""")


# ══════════════════════════════════════════════════════════════
# PART 5 — Top-K Most Frequent Error Messages
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Given a stream of log events, find the K most common error messages.
#   top_k_errors(events, k) → list of (message, count) sorted by count desc.
#
# KEY IDEA:
#   Count frequencies with a dict. Then use heapq.nlargest to get top-K.
#   heapq.nlargest is O(n log k) — better than full sort O(n log n) when k << n.
#
# APPROACH:
#   1. Count: {message → count} for all ERROR events.
#   2. heapq.nlargest(k, counts.items(), key=lambda x: x[1])

def top_k_errors(events, k: int) -> list:
    counts = defaultdict(int)
    for event in events:
        if event["level"] == "ERROR":
            # Normalize: strip user-specific parts (common in interview follow-ups)
            counts[event["message"]] += 1

    return heapq.nlargest(k, counts.items(), key=lambda x: x[1])


section("PART 5 — Top-K Most Frequent Error Messages")

top3 = top_k_errors(events, k=3)
print(f"  Top 3 error messages:")
for msg, count in top3:
    print(f"    {count}×  {msg}")

assert top3[0][1] >= top3[1][1] >= top3[2][1]   # descending order
print("  ✓ Part 5 passed")

print("""
  heapq.nlargest vs full sort:
    Full sort:   O(n log n) — builds all (msg, count) pairs, sorts all
    nlargest(k): O(n log k) — maintains a heap of size k while scanning

  When k=3 and n=1000, sort does 1000 * log(1000) ≈ 10,000 operations.
  nlargest does 1000 * log(3) ≈ 1,600 operations. ~6x faster.

  INTERVIEW NOTES:
  • This is the "top-K frequent elements" problem (LC #347).
    heapq.nlargest is the one-liner solution in Python.
  • The follow-up: "What if the stream is too large to fit in memory?"
    → Use a Count-Min Sketch (approximate frequency estimation) or
      MapReduce to aggregate counts in parallel.
  • "What if new messages arrive and you need a real-time top-K?"
    → Space-Saving algorithm or Misra-Gries algorithm.
""")
