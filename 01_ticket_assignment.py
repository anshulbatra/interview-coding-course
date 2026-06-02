"""
01 — Support Ticket Assignment System
=======================================
Build a support platform that assigns incoming tickets to agents.
Each part adds a new constraint on who can receive a ticket.

WHY THIS IS ASKED:
  Tests ability to layer constraints cleanly — a common real-world
  pattern in scheduling, routing, and dispatch systems.
  Probes: greedy algorithms, filtering, data modelling.

INTERVIEW TIPS (read before coding):
  1. Read all parts first so your data model can handle Part 4 from the start.
  2. Keep the core loop simple: filter → pick minimum → update state → record.
  3. Each part only changes the FILTER step — that's the key insight.

Run: uv run python 01_ticket_assignment.py
"""


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — Basic Load-Based Assignment
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Assign each ticket to the agent with the LOWEST current workload.
#   Tie-break rule: pick the agent appearing EARLIER in the agents list.
#   After each assignment, add the ticket's duration to that agent's workload.
#
# KEY IDEA:
#   "Pick the minimum each time" = greedy approach.
#   A simple loop + min() works here. For 10,000 agents, use heapq.
#
# APPROACH (plain English before code):
#   1. Create a workload dict starting at 0 for each agent.
#   2. For every ticket, use min(agents, key=workload) — Python's min()
#      scans left-to-right, so the FIRST minimum wins ties automatically.
#   3. Add the ticket's duration to the chosen agent's workload.
#   4. Record the (ticketId, agent) pair.

def assign_tickets_v1(agents, tickets):
    workload = {agent: 0 for agent in agents}
    assignments = []

    for ticket in tickets:
        chosen = min(agents, key=lambda a: workload[a])
        workload[chosen] += ticket["duration"]
        assignments.append({"ticketId": ticket["id"], "agent": chosen})

    return assignments


section("PART 1 — Basic Load-Based Assignment")

agents_1 = ["alice", "bob", "charlie"]
tickets_1 = [
    {"id": "t1", "duration": 5},
    {"id": "t2", "duration": 3},
    {"id": "t3", "duration": 7},
    {"id": "t4", "duration": 2},
    {"id": "t5", "duration": 4},
]

result_1 = assign_tickets_v1(agents_1, tickets_1)
for r in result_1:
    print(f"  {r}")

expected_1 = [
    {"ticketId": "t1", "agent": "alice"},
    {"ticketId": "t2", "agent": "bob"},
    {"ticketId": "t3", "agent": "charlie"},
    {"ticketId": "t4", "agent": "bob"},
    {"ticketId": "t5", "agent": "alice"},
]
assert result_1 == expected_1, f"FAIL: {result_1}"
print("\n  ✓ Part 1 passed")

print("""
  Walk-through of workloads after each ticket:
    t1 → alice  (workloads: alice=0, bob=0, charlie=0 → alice first)
         after: alice=5, bob=0, charlie=0
    t2 → bob    (bob and charlie tied at 0, bob is earlier)
         after: alice=5, bob=3, charlie=0
    t3 → charlie (charlie=0 is minimum)
         after: alice=5, bob=3, charlie=7
    t4 → bob    (bob=3 is minimum)
         after: alice=5, bob=5, charlie=7
    t5 → alice  (alice=5, bob=5 tied — alice is earlier)
         after: alice=9, bob=5, charlie=7

  INTERVIEW NOTES:
  • Time: O(T × A) — fine for small A. For large A, use a min-heap
    of (workload, index) to get O(T log A).
  • Don't use sorted() here — you only need the minimum each time.
  • Part 2 will restrict which agents are eligible per ticket.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — Skill-Based Assignment
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Agents are now objects with a "skills" list. Each ticket requires
#   a specific skill. Only agents with that skill are eligible.
#   Among eligible agents, still pick the one with lowest workload.
#   If no agent has the required skill → assign None (don't update workload).
#
# KEY IDEA:
#   Add a FILTER step before picking the minimum.
#   Store skills as sets for O(1) membership checks.
#
# APPROACH:
#   1. Build a skill_map: { agent_name → set(skills) }.
#   2. For each ticket, filter agents whose skills include ticket["skill"].
#   3. If eligible is empty → None.
#   4. Otherwise, pick min by workload and update.

def assign_tickets_v2(agents, tickets):
    workload  = {a["name"]: 0 for a in agents}
    skill_map = {a["name"]: set(a["skills"]) for a in agents}
    names     = [a["name"] for a in agents]          # preserve order for tie-break
    assignments = []

    for ticket in tickets:
        required = ticket["skill"]
        eligible = [n for n in names if required in skill_map[n]]

        if not eligible:
            assignments.append({"ticketId": ticket["id"], "agent": None})
            continue

        chosen = min(eligible, key=lambda a: workload[a])
        workload[chosen] += ticket["duration"]
        assignments.append({"ticketId": ticket["id"], "agent": chosen})

    return assignments


section("PART 2 — Skill-Based Assignment")

agents_2 = [
    {"name": "alice",   "skills": ["billing", "refund"]},
    {"name": "bob",     "skills": ["technical"]},
    {"name": "charlie", "skills": ["billing", "technical"]},
]
tickets_2 = [
    {"id": "t1", "duration": 5, "skill": "billing"},
    {"id": "t2", "duration": 3, "skill": "technical"},
    {"id": "t3", "duration": 4, "skill": "refund"},
    {"id": "t4", "duration": 2, "skill": "technical"},
]

result_2 = assign_tickets_v2(agents_2, tickets_2)
for r in result_2:
    print(f"  {r}")

expected_2 = [
    {"ticketId": "t1", "agent": "alice"},
    {"ticketId": "t2", "agent": "bob"},
    {"ticketId": "t3", "agent": "alice"},
    {"ticketId": "t4", "agent": "charlie"},
]
assert result_2 == expected_2, f"FAIL: {result_2}"
print("\n  ✓ Part 2 passed")

print("""
  Walk-through:
    t1 (billing) → eligible: alice, charlie (workloads: 0, 0) → alice (earlier)
       after: alice=5, bob=0, charlie=0
    t2 (technical) → eligible: bob, charlie → bob (workload 0 < charlie 0, bob earlier)
       after: alice=5, bob=3, charlie=0
    t3 (refund) → eligible: alice only → alice
       after: alice=9, bob=3, charlie=0
    t4 (technical) → eligible: bob (3), charlie (0) → charlie (lower)
       after: alice=9, bob=3, charlie=2

  INTERVIEW NOTES:
  • Using set() for skills makes 'in' check O(1) vs O(n) for a list.
  • Unassigned tickets don't affect workload — the 'continue' statement
    is the correct place to skip the workload update.
  • Part 3 adds time-window availability on top of skills.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Availability Windows
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Agents now have available_from and available_until timestamps.
#   Tickets now have a created_at timestamp.
#   An agent is eligible only if:
#     (1) they have the required skill, AND
#     (2) ticket.created_at is within [available_from, available_until].
#
# KEY IDEA:
#   Two-condition filter. Both conditions must be true.
#   The pattern stays the same: filter → min → update.
#
# APPROACH:
#   Add the availability check alongside the skill check in the filter.

def assign_tickets_v3(agents, tickets):
    workload = {a["name"]: 0 for a in agents}
    assignments = []

    for ticket in tickets:
        required = ticket["skill"]
        t = ticket["created_at"]

        eligible = [
            a["name"] for a in agents
            if required in a["skills"]
            and a["available_from"] <= t <= a["available_until"]
        ]

        if not eligible:
            assignments.append({"ticketId": ticket["id"], "agent": None})
            continue

        chosen = min(eligible, key=lambda a: workload[a])
        workload[chosen] += ticket["duration"]
        assignments.append({"ticketId": ticket["id"], "agent": chosen})

    return assignments


section("PART 3 — Availability Windows")

agents_3 = [
    {"name": "alice", "skills": ["billing"], "available_from": 0,  "available_until": 10},
    {"name": "bob",   "skills": ["billing"], "available_from": 5,  "available_until": 20},
]
tickets_3 = [
    {"id": "t1", "duration": 4, "skill": "billing", "created_at": 1},
    {"id": "t2", "duration": 3, "skill": "billing", "created_at": 6},
    {"id": "t3", "duration": 5, "skill": "billing", "created_at": 11},
]

result_3 = assign_tickets_v3(agents_3, tickets_3)
for r in result_3:
    print(f"  {r}")

expected_3 = [
    {"ticketId": "t1", "agent": "alice"},
    {"ticketId": "t2", "agent": "bob"},
    {"ticketId": "t3", "agent": "bob"},
]
assert result_3 == expected_3, f"FAIL: {result_3}"
print("\n  ✓ Part 3 passed")

print("""
  Walk-through:
    t1 (created_at=1): alice available [0–10] ✓, bob [5–20] ✗
       → alice only eligible → alice
    t2 (created_at=6): alice [0–10] ✓, bob [5–20] ✓
       → workloads: alice=4, bob=0 → bob (lower)
    t3 (created_at=11): alice [0–10] ✗, bob [5–20] ✓
       → bob only eligible → bob

  INTERVIEW NOTES:
  • The range check `from <= t <= until` is inclusive on both ends.
  • Notice: even though alice has lower total workload going into t3,
    she is NOT available — availability filters BEFORE the workload check.
  • Part 4 adds a hard cap on total number of tickets per agent.
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Per-Agent Ticket Limit
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Agents now have a max_tickets field. Once an agent has been assigned
#   that many tickets, they are no longer eligible for new ones.
#   If no agent is eligible → assign None.
#
# KEY IDEA:
#   Capacity constraint — add one more condition to the eligibility filter.
#   Track a ticket_count dict alongside workload.
#
# APPROACH:
#   Add: ticket_count[agent] < agent.max_tickets to the filter.

def assign_tickets_v4(agents, tickets):
    workload     = {a["name"]: 0 for a in agents}
    ticket_count = {a["name"]: 0 for a in agents}
    assignments  = []

    for ticket in tickets:
        required = ticket["skill"]

        eligible = [
            a["name"] for a in agents
            if required in a["skills"]
            and ticket_count[a["name"]] < a["max_tickets"]
        ]

        if not eligible:
            assignments.append({"ticketId": ticket["id"], "agent": None})
            continue

        chosen = min(eligible, key=lambda a: workload[a])
        workload[chosen]     += ticket["duration"]
        ticket_count[chosen] += 1
        assignments.append({"ticketId": ticket["id"], "agent": chosen})

    return assignments


section("PART 4 — Per-Agent Ticket Limit")

agents_4 = [
    {"name": "alice", "skills": ["billing"], "max_tickets": 1},
    {"name": "bob",   "skills": ["billing"], "max_tickets": 2},
]
tickets_4 = [
    {"id": "t1", "duration": 5, "skill": "billing"},
    {"id": "t2", "duration": 1, "skill": "billing"},
    {"id": "t3", "duration": 1, "skill": "billing"},
    {"id": "t4", "duration": 1, "skill": "billing"},
]

result_4 = assign_tickets_v4(agents_4, tickets_4)
for r in result_4:
    print(f"  {r}")

expected_4 = [
    {"ticketId": "t1", "agent": "alice"},
    {"ticketId": "t2", "agent": "bob"},
    {"ticketId": "t3", "agent": "bob"},
    {"ticketId": "t4", "agent": None},
]
assert result_4 == expected_4, f"FAIL: {result_4}"
print("\n  ✓ Part 4 passed")

print("""
  Walk-through:
    t1: alice (0<1 cap) and bob (0<2 cap) eligible. workloads: 0,0 → alice
        counts: alice=1, bob=0
    t2: alice (1 == 1 cap, INELIGIBLE), bob (0<2) eligible → bob
        counts: alice=1, bob=1
    t3: alice ineligible, bob (1<2) eligible → bob
        counts: alice=1, bob=2
    t4: alice ineligible, bob (2==2 cap, INELIGIBLE) → None

  BIG PICTURE — THE PATTERN ACROSS ALL 4 PARTS:
  ┌──────────────────────────────────────────────────────────┐
  │  for each ticket:                                        │
  │    eligible = [a for a in agents if <filters...>]        │
  │    if not eligible: → None                               │
  │    chosen = min(eligible, key=workload)                  │
  │    update_state(chosen, ticket)                          │
  │    record(ticket, chosen)                                │
  └──────────────────────────────────────────────────────────┘
  Each part adds exactly ONE filter condition. The loop skeleton
  never changes. This is the key insight to communicate in an interview.

  ADVANCED FOLLOW-UP — "Scale this to 100k agents":
  → Use a min-heap (heapq) of (workload, idx, name).
  → Each assignment: heappop → update workload → heappush.
  → Time: O(T log A) vs O(T × A) for the simple scan.
""")
