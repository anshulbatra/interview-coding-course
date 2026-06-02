"""
02 — Wallet Transaction Reconciliation
========================================
Build a wallet ledger. Users can deposit and withdraw funds.
Each part makes the ledger smarter: reject overdrafts, cover shortfalls
from a platform wallet, then produce time-bucketed reports.

WHY THIS IS ASKED:
  Financial systems require precise ordering, rejection logic, and coverage
  rules. This tests stateful processing, dict manipulation, and the ability
  to build progressively richer logic on a simple data structure.
  Companies: Stripe, Rippling (payroll/billing).

Run: uv run python 02_wallet_ledger.py
"""


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — Balance Aggregation
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Given a list of transactions {wallet, amount} (positive = deposit,
#   negative = withdrawal), compute each wallet's final balance.
#   Return ONLY wallets with a positive (> 0) final balance.
#
# KEY IDEA:
#   "Group and sum" — the foundation of every ledger.
#   No ordering concern yet; just add up all amounts per wallet.
#
# APPROACH:
#   1. Walk through transactions, accumulating amounts per wallet in a dict.
#   2. At the end, filter out wallets with balance ≤ 0.

def get_balances(transactions):
    balances = {}
    for txn in transactions:
        wallet = txn["wallet"]
        balances[wallet] = balances.get(wallet, 0) + txn["amount"]
    # Return only positive balances
    return {w: b for w, b in balances.items() if b > 0}


section("PART 1 — Balance Aggregation")

transactions_1 = [
    {"wallet": "w1", "amount":  100},
    {"wallet": "w2", "amount":   50},
    {"wallet": "w1", "amount":  -30},
    {"wallet": "w3", "amount":  200},
    {"wallet": "w2", "amount":  -50},
]

result_1 = get_balances(transactions_1)
print(f"  {result_1}")
assert result_1 == {"w1": 70, "w3": 200}, f"FAIL: {result_1}"
print("  ✓ Part 1 passed")

print("""
  Walk-through:
    w1: 100 + (-30) = 70   → positive, included
    w2:  50 + (-50) =  0   → zero, excluded
    w3: 200             = 200   → positive, included

  INTERVIEW NOTES:
  • dict.get(key, 0) avoids KeyError — standard pattern for accumulation.
  • "Positive" means > 0, NOT >= 0. Read the spec carefully.
  • Part 2 adds ordering: a withdrawal can only happen if the wallet
    already has enough funds — ORDER matters now.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — Reject Negative Balances
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Process transactions IN ORDER. Reject any transaction that would
#   make the wallet balance go negative. Return (balances, rejected_list).
#   Include ALL wallets in the balances dict (even those with zero balance).
#
# KEY IDEA:
#   We must CHECK BEFORE APPLYING: "what would the new balance be?"
#   If it's negative, reject — otherwise apply.
#
# APPROACH:
#   For each transaction:
#     new_balance = current_balance + amount
#     if new_balance < 0 → rejected.append(txn), skip
#     else → apply

def process_transactions(transactions):
    balances = {}
    rejected = []

    for txn in transactions:
        wallet = txn["wallet"]
        current = balances.get(wallet, 0)
        new_balance = current + txn["amount"]

        if new_balance < 0:
            rejected.append(txn)
        else:
            balances[wallet] = new_balance

    return balances, rejected


section("PART 2 — Reject Negative Balances")

transactions_2 = [
    {"wallet": "w1", "amount":  100},
    {"wallet": "w1", "amount": -150},   # would go to -50 → REJECTED
    {"wallet": "w2", "amount":   50},
    {"wallet": "w1", "amount":  -80},   # w1 still has 100, 100-80=20 → OK
    {"wallet": "w2", "amount": -100},   # w2 only has 50, 50-100=-50 → REJECTED
]

balances_2, rejected_2 = process_transactions(transactions_2)
print(f"  balances : {balances_2}")
print(f"  rejected : {rejected_2}")

assert balances_2 == {"w1": 20, "w2": 50}, f"FAIL balances: {balances_2}"
assert rejected_2 == [
    {"wallet": "w1", "amount": -150},
    {"wallet": "w2", "amount": -100},
], f"FAIL rejected: {rejected_2}"
print("  ✓ Part 2 passed")

print("""
  Walk-through (order matters!):
    txn1: w1 = 0 + 100 = 100 → apply
    txn2: w1 = 100 + (-150) = -50 → REJECT (saved: w1 still = 100)
    txn3: w2 = 0 + 50 = 50 → apply
    txn4: w1 = 100 + (-80) = 20 → apply (txn2 rejection means w1 is still 100)
    txn5: w2 = 50 + (-100) = -50 → REJECT

  INTERVIEW NOTES:
  • The rejection of txn2 "saves" 100 in w1, which allows txn4 to succeed.
    This is why ORDER matters — you can't just pre-compute balances.
  • Return ALL wallets in balances (w2=50 even though it was never negative).
  • Part 3 adds a platform wallet that covers shortfalls instead of rejecting.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Platform Coverage
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   When a withdrawal would make a wallet negative, instead of rejecting:
#     1. Transfer just enough FROM the platform wallet to bring it to zero.
#     2. Then allow the withdrawal (wallet ends at 0 or above).
#   Assume the platform wallet always has sufficient funds.
#   Return the TOTAL amount covered by the platform.
#
# KEY IDEA:
#   shortfall = max(0, -(current + amount))
#   Cover the shortfall: add shortfall to wallet, deduct from platform.
#
# APPROACH:
#   If new_balance < 0 and wallet != platform:
#     shortfall = -new_balance
#     platform_balance -= shortfall
#     wallet_balance = 0
#     then apply the withdrawal: wallet_balance += amount
#     total_coverage += shortfall

def process_with_coverage(transactions, platform_wallet):
    balances = {}
    total_coverage = 0

    for txn in transactions:
        wallet = txn["wallet"]
        current = balances.get(wallet, 0)
        new_balance = current + txn["amount"]

        if wallet != platform_wallet and new_balance < 0:
            shortfall = -new_balance
            balances[platform_wallet] = balances.get(platform_wallet, 0) - shortfall
            balances[wallet] = new_balance + shortfall   # = 0 after top-up, then withdrawal applied
            total_coverage += shortfall
        else:
            balances[wallet] = new_balance

    return total_coverage


section("PART 3 — Platform Coverage")

transactions_3 = [
    {"wallet": "platform", "amount": 1000},
    {"wallet": "w1",       "amount":  100},
    {"wallet": "w1",       "amount": -150},   # shortfall = 50 → platform covers 50
    {"wallet": "w2",       "amount":   50},
    {"wallet": "w2",       "amount": -100},   # shortfall = 50 → platform covers 50
    {"wallet": "w1",       "amount":  -30},   # w1=0, shortfall = 30 → platform covers 30
]

coverage = process_with_coverage(transactions_3, "platform")
print(f"  total coverage: {coverage}")
assert coverage == 130, f"FAIL: {coverage}"
print("  ✓ Part 3 passed")

print("""
  Walk-through:
    platform: 0 + 1000 = 1000
    w1: 0 + 100 = 100
    w1: 100 + (-150) = -50 → shortfall=50, platform: 1000-50=950, w1: -50+50=0 then applied→0
    w2: 0 + 50 = 50
    w2: 50 + (-100) = -50 → shortfall=50, platform: 950-50=900, w2: 0
    w1: 0 + (-30) = -30 → shortfall=30, platform: 900-30=870, w1: 0
    Total coverage = 50 + 50 + 30 = 130 ✓

  INTERVIEW NOTES:
  • shortfall = -new_balance because new_balance is negative.
    Example: new_balance=-50 → shortfall=50.
  • After coverage, wallet ends at 0 (not below 0).
  • The formula: wallet = new_balance + shortfall
    = -50 + 50 = 0 (from top-up + withdrawal already baked in).
  • Part 4 groups coverage by day so we can see daily cost.
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Daily Coverage Summary
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Transactions now include a "day" field.
#   Return a dict mapping each day → total platform coverage on that day.
#   Only include days where coverage > 0.
#
# KEY IDEA:
#   Same logic as Part 3, but also bucket coverage by day.
#   This is the "group-by-aggregate" pattern: {day: total_coverage}.
#
# APPROACH:
#   Same as Part 3, but when recording coverage also do:
#     daily_coverage[txn["day"]] += shortfall

def daily_coverage_summary(transactions, platform_wallet):
    balances = {}
    daily_coverage = {}

    for txn in transactions:
        wallet = txn["wallet"]
        day    = txn.get("day")
        current = balances.get(wallet, 0)
        new_balance = current + txn["amount"]

        if wallet != platform_wallet and new_balance < 0:
            shortfall = -new_balance
            balances[platform_wallet] = balances.get(platform_wallet, 0) - shortfall
            balances[wallet] = new_balance + shortfall
            if day is not None:
                daily_coverage[day] = daily_coverage.get(day, 0) + shortfall
        else:
            balances[wallet] = new_balance

    return daily_coverage


section("PART 4 — Daily Coverage Summary")

transactions_4 = [
    {"wallet": "platform", "amount": 1000, "day": 1},
    {"wallet": "w1",       "amount":  100, "day": 1},
    {"wallet": "w1",       "amount": -150, "day": 2},   # coverage=50 on day 2
    {"wallet": "w2",       "amount":   50, "day": 2},
    {"wallet": "w2",       "amount": -100, "day": 3},   # coverage=50 on day 3
]

summary = daily_coverage_summary(transactions_4, "platform")
print(f"  {summary}")
assert summary == {2: 50, 3: 50}, f"FAIL: {summary}"
print("  ✓ Part 4 passed")

print("""
  INTERVIEW NOTES:
  • Pattern: "group-by, aggregate" is everywhere in data-heavy interviews.
    In Python: dict.get(key, 0) += value is the idiomatic one-liner.
  • A pandas user would reach for groupby().sum() — that's fine to mention,
    but implement it manually in an interview.
  • Possible extension: "What if a transaction spans midnight?"
    → Each transaction has one day; the coverage is recorded on that day.
  • Possible extension: "Return per-wallet, per-day coverage."
    → Key becomes (wallet, day) instead of just day.
""")
