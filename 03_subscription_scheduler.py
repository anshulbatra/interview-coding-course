"""
03 — Subscription Notification Scheduler
==========================================
Build an email scheduler for subscription lifecycle events. Users get
Welcome, Reminder, Renewed, Changed, and Expired emails based on computed
dates. Each part makes the scheduler more dynamic.

WHY THIS IS ASKED:
  Real companies (Rippling, Stripe) send time-based notifications at scale.
  This tests: date arithmetic, sorting by derived keys, stateful timeline
  management, and handling retroactive changes cleanly.

CORE INSIGHT (read first):
  Convert every schedule key to an ABSOLUTE DAY, then sort.
  Never sort strings that contain numbers — sort (day, text) tuples.

Run: uv run python 03_subscription_scheduler.py
"""

from bisect import bisect_right


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — Basic Schedule
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Each user has: name, plan, start (day), duration (days).
#   The schedule dict maps keys → notification label:
#     "start" → send on user.start
#     "end"   → send on user.start + user.duration
#     -N      → send on end - N  (negative integer offset from end)
#   Return formatted strings sorted by day.
#
# KEY IDEA:
#   Translate all keys to absolute days, collect (day, string) tuples,
#   sort by day, then extract the strings.
#
# APPROACH:
#   For each user and each schedule key:
#     compute absolute day from the key type
#     append (day, formatted_string)
#   Sort the list by day, return just the strings.

def send_emails(users, schedule):
    events = []

    for user in users:
        start = user["start"]
        end   = start + user["duration"]
        name  = user["name"]
        plan  = user["plan"]

        for key, label in schedule.items():
            if key == "start":
                day = start
            elif key == "end":
                day = end
            else:
                day = end + key   # key is a negative int like -15 → end - 15

            events.append((day, f"{day}: [{label}] Subscription for {name} ({plan})"))

    events.sort(key=lambda x: x[0])
    return [text for _, text in events]


section("PART 1 — Basic Schedule")

users_1 = [
    {"name": "John",  "plan": "Silver", "start": 0, "duration": 30},
    {"name": "Alice", "plan": "Gold",   "start": 1, "duration": 15},
]
schedule_1 = {
    "start": "Welcome",
    -15:     "Upcoming expiration",
    "end":   "Expired",
}

result_1 = send_emails(users_1, schedule_1)
for r in result_1:
    print(f"  {r}")

expected_1 = [
    "0: [Welcome] Subscription for John (Silver)",
    "1: [Welcome] Subscription for Alice (Gold)",
    "1: [Upcoming expiration] Subscription for Alice (Gold)",
    "15: [Upcoming expiration] Subscription for John (Silver)",
    "16: [Expired] Subscription for Alice (Gold)",
    "30: [Expired] Subscription for John (Silver)",
]
assert result_1 == expected_1, f"FAIL:\n{result_1}"
print("\n  ✓ Part 1 passed")

print("""
  Key calculations:
    John  (start=0, end=30): Welcome→0, Upcoming→30-15=15, Expired→30
    Alice (start=1, end=16): Welcome→1, Upcoming→16-15=1,  Expired→16

  Tie on day 1: Alice's Welcome AND Alice's Upcoming expiration both land
  on day 1. Sort is stable — they appear in schedule dict insertion order.

  INTERVIEW NOTES:
  • Sort tuples (day, text), not strings. "15" < "9" as strings!
  • Python dicts preserve insertion order (3.7+), so tie-breaking is
    deterministic if you need it, but don't rely on it without a note.
  • Part 2 adds mid-subscription plan changes.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — Plan Changes
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   A "changes" list is provided: [{name, new_plan, day}, ...]
#   Rules:
#     • Add a [Changed] notification on the change day showing the new plan.
#     • Notifications whose scheduled day >= change day should show new plan.
#     • End date does NOT change.
#
# KEY IDEA:
#   Build a "plan timeline" per user: sorted list of (change_day, plan).
#   For any given notification day, find the plan active at that day using
#   binary search (bisect_right on the change days).
#
# APPROACH:
#   1. Group changes by user name.
#   2. For each notification day → plan_at(name, day) resolves the plan.
#   3. Also emit a [Changed] event on each change day.

def send_emails_v2(users, schedule, changes):
    # Build per-user plan timeline: {name: [(change_day, new_plan), ...]}
    plan_timelines = {}
    for ch in changes:
        plan_timelines.setdefault(ch["name"], []).append((ch["day"], ch["new_plan"]))
    for name in plan_timelines:
        plan_timelines[name].sort()

    def plan_at(name, original_plan, day):
        timeline = plan_timelines.get(name, [])
        if not timeline:
            return original_plan
        change_days = [d for d, _ in timeline]
        idx = bisect_right(change_days, day) - 1
        return timeline[idx][1] if idx >= 0 else original_plan

    events = []

    for user in users:
        start = user["start"]
        end   = start + user["duration"]
        name  = user["name"]
        original = user["plan"]

        # Generate schedule notifications with plan resolved at each day
        for key, label in schedule.items():
            if key == "start":
                day = start
            elif key == "end":
                day = end
            else:
                day = end + key

            plan = plan_at(name, original, day)
            events.append((day, f"{day}: [{label}] Subscription for {name} ({plan})"))

        # Add [Changed] events
        for ch_day, new_plan in plan_timelines.get(name, []):
            events.append((ch_day, f"{ch_day}: [Changed] Subscription for {name} ({new_plan})"))

    events.sort(key=lambda x: x[0])
    return [text for _, text in events]


section("PART 2 — Plan Changes")

changes_2 = [
    {"name": "John", "new_plan": "Gold", "day": 5},
]

result_2 = send_emails_v2(users_1, schedule_1, changes_2)
for r in result_2:
    print(f"  {r}")

expected_2 = [
    "0: [Welcome] Subscription for John (Silver)",
    "1: [Welcome] Subscription for Alice (Gold)",
    "1: [Upcoming expiration] Subscription for Alice (Gold)",
    "5: [Changed] Subscription for John (Gold)",
    "15: [Upcoming expiration] Subscription for John (Gold)",
    "16: [Expired] Subscription for Alice (Gold)",
    "30: [Expired] Subscription for John (Gold)",
]
assert result_2 == expected_2, f"FAIL:\n{result_2}"
print("\n  ✓ Part 2 passed")

print("""
  Plan resolution for John:
    Welcome on day 0: change_day=5 > 0 → plan = Silver (before change)
    Upcoming on day 15: change_day=5 ≤ 15 → plan = Gold (after change)
    Expired on day 30: change_day=5 ≤ 30 → plan = Gold

  bisect_right([5], 0) = 0 → idx = -1 → Silver (original)
  bisect_right([5], 15) = 1 → idx = 0 → Gold

  INTERVIEW NOTES:
  • bisect_right is O(log n) vs linear scan over plan_changes.
    For most interviews, a linear scan is acceptable — mention the upgrade.
  • Part 3 adds renewals that EXTEND the end date, which forces us to
    recalculate future notifications.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Renewals
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Changes can now include "extension" (number of days to add to end).
#   Rules:
#     • Add a [Renewed] notification on renewal day.
#     • Extend end: new_end = old_end + extension.
#     • Past schedule emails (day ≤ renewal_day) REMAIN unchanged.
#     • Future schedule emails (day > renewal_day) are RECALCULATED
#       from the new end date.
#     • If plan change + renewal happen on the same day, process plan first.
#
# KEY IDEA:
#   Separate the EVENT DAYS from their PLAN LABELS.
#   Store (day, label) pairs; resolve plan labels at the very end.
#   When a renewal happens at day R:
#     - Keep events with day ≤ R (already "past" or "today")
#     - Remove events with day > R (they were from the old end date)
#     - Regenerate events with day > R using the new end date
#
# APPROACH:
#   1. Generate initial (day, label) pairs.
#   2. For each renewal at day R:
#      a. Filter out (day, label) where day > R.
#      b. Update end += extension.
#      c. Regenerate schedule notifications for day > R using new end.
#      d. Add (R, "Renewed").
#   3. Add (day, "Changed") for plan-change events.
#   4. Resolve plan labels at the end using plan_at(day).
#   5. Sort and return.

def send_emails_v3(users, schedule, changes):
    # Build per-user change list, sorted by day
    user_changes = {}
    for ch in changes:
        user_changes.setdefault(ch["name"], []).append(ch)
    for name in user_changes:
        user_changes[name].sort(key=lambda c: c["day"])

    all_events = []

    for user in users:
        start = user["start"]
        end   = start + user["duration"]
        name  = user["name"]
        original_plan = user["plan"]

        # Plan timeline: list of (day, new_plan) — built from changes
        plan_timeline = [
            (ch["day"], ch["new_plan"])
            for ch in user_changes.get(name, [])
            if "new_plan" in ch
        ]

        def plan_at(day):
            current = original_plan
            for ch_day, plan in plan_timeline:
                if ch_day <= day:
                    current = plan
            return current

        # Helper: generate (day, label) pairs for schedule keys
        # Only include days > from_day (so we can control what to regenerate)
        def gen_events(current_end, from_day):
            result = []
            for key, label in schedule.items():
                if key == "start":
                    day = start
                elif key == "end":
                    day = current_end
                else:
                    day = current_end + key

                if day > from_day:
                    result.append((day, label))
            return result

        # Start with all events (from_day=-1 means include everything)
        user_event_days = gen_events(end, from_day=-1)

        # Process renewals
        for ch in user_changes.get(name, []):
            if "extension" not in ch:
                continue
            r_day = ch["day"]
            # Keep only events scheduled on or before renewal day
            user_event_days = [(d, l) for d, l in user_event_days if d <= r_day]
            # Update end date
            end += ch["extension"]
            # Regenerate future events from new end date
            user_event_days += gen_events(end, from_day=r_day)
            # Add Renewed event
            user_event_days.append((r_day, "Renewed"))

        # Add plan-change events
        for ch in user_changes.get(name, []):
            if "new_plan" in ch:
                user_event_days.append((ch["day"], "Changed"))

        # Resolve plan labels and format strings
        for day, label in user_event_days:
            plan = plan_at(day)
            all_events.append((day, f"{day}: [{label}] Subscription for {name} ({plan})"))

    all_events.sort(key=lambda x: x[0])
    return [text for _, text in all_events]


section("PART 3 — Renewals")

changes_3 = [
    {"name": "John",  "new_plan": "Gold", "day": 5},
    {"name": "Alice", "extension": 15,    "day": 3},
]

result_3 = send_emails_v3(users_1, schedule_1, changes_3)
for r in result_3:
    print(f"  {r}")

expected_3 = [
    "0: [Welcome] Subscription for John (Silver)",
    "1: [Welcome] Subscription for Alice (Gold)",
    "1: [Upcoming expiration] Subscription for Alice (Gold)",
    "3: [Renewed] Subscription for Alice (Gold)",
    "5: [Changed] Subscription for John (Gold)",
    "15: [Upcoming expiration] Subscription for John (Gold)",
    "16: [Upcoming expiration] Subscription for Alice (Gold)",
    "30: [Expired] Subscription for John (Gold)",
    "31: [Expired] Subscription for Alice (Gold)",
]
assert result_3 == expected_3, f"FAIL:\n{result_3}"
print("\n  ✓ Part 3 passed")

print("""
  Trace for Alice (start=1, original end=16):
    Initial events: (1, Welcome), (1, Upcoming exp.), (16, Expired)

    Renewal at day 3, extension=15:
      Keep day ≤ 3: (1, Welcome), (1, Upcoming exp.)
      new end = 16 + 15 = 31
      Regenerate day > 3 from end=31:
        start: day=1, 1 > 3? No → skip
        -15:   day=31-15=16, 16 > 3 → add (16, Upcoming exp.)
        end:   day=31, 31 > 3 → add (31, Expired)
      Add (3, Renewed)
    Final: (1,Welcome),(1,Upcoming),(16,Upcoming),(31,Expired),(3,Renewed)

  Key design insight:
    Separating (day, label) generation from plan label resolution
    means plan changes and renewals don't interfere with each other.
    This is the "late binding" pattern.

  INTERVIEW NOTES:
  • The rule "past emails remain" = keep events with day ≤ renewal_day.
  • Alice's original Upcoming-expiration at day 1 is kept (1 ≤ 3).
  • Alice's original Expired at day 16 is removed (16 > 3) and replaced
    by Expired at day 31 (from new end).
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Multiple Offsets (No Hardcoding)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   The schedule now has multiple numeric offsets (-30, -15, -1).
#   The code must handle ANY number of offsets without special-casing.
#
# KEY IDEA:
#   Our Part 3 implementation ALREADY handles this — numeric keys are
#   processed uniformly with `end + key`. Just verify it works.
#   This part teaches the Open/Closed Principle: open to new offsets,
#   closed to code changes.

section("PART 4 — Multiple Offsets (No Hardcoding)")

schedule_4 = {
    "start": "Welcome",
    -30:     "30 days left",
    -15:     "Upcoming expiration",
    -1:      "Expiring tomorrow",
    "end":   "Expired",
}

users_4 = [
    {"name": "John", "plan": "Pro", "start": 0, "duration": 35},
]

result_4 = send_emails_v3(users_4, schedule_4, [])
for r in result_4:
    print(f"  {r}")

print("""
  ✓ Part 4: any integer offset in the schedule dict is handled
    generically. No if/elif for -30 or -15 anywhere in the code.

  INTERVIEW NOTES:
  • This is the Open/Closed Principle: you can add -7 ("One week left")
    to the schedule dict without touching the scheduler code at all.
  • Treat schedule as DATA, not as control flow.
  • Interviewer test: "Add a +2 day grace-period email."
    → Just add 2: "Grace period email" to the schedule. Done.
""")
