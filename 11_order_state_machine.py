"""
11 — Order State Machine
=========================
Build an order management system. Each part adds a real-world requirement:
valid transitions, inventory, discounts, and a full audit log.

WHY THIS IS ASKED:
  E-commerce and SaaS companies (Stripe Billing, Rippling's expense system)
  need reliable order lifecycles. This tests: state machine design, guard
  conditions, inventory management, strategy pattern for discounts, and
  event sourcing for auditability.

Run: uv run python 11_order_state_machine.py
"""

from enum import Enum, auto
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — Orders with Status
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Implement Order with:
#     create_order(order_id, items)  → Order object
#     order.status                   → current status string
#   Valid statuses: PENDING, CONFIRMED, SHIPPED, DELIVERED, CANCELLED
#
# KEY IDEA:
#   Use an Enum for statuses — prevents typos and enables IDE completion.

class OrderStatus(Enum):
    PENDING   = auto()
    CONFIRMED = auto()
    SHIPPED   = auto()
    DELIVERED = auto()
    CANCELLED = auto()


@dataclass
class OrderItem:
    product_id: str
    quantity:   int
    unit_price: float

    @property
    def subtotal(self):
        return self.quantity * self.unit_price


@dataclass
class Order:
    order_id: str
    items:    list
    status:   OrderStatus = OrderStatus.PENDING
    discount: float       = 0.0   # discount amount (not percentage)

    @property
    def total(self):
        return max(0, sum(i.subtotal for i in self.items) - self.discount)


def create_order(order_id, items):
    return Order(order_id=order_id, items=items)


section("PART 1 — Orders with Status")

order = create_order("ORD-001", [
    OrderItem("shirt", 2, 25.00),
    OrderItem("pants", 1, 60.00),
])
print(f"  Order {order.order_id}: status={order.status.name}, total=${order.total}")

assert order.status == OrderStatus.PENDING
assert order.total  == 110.00
print("  ✓ Part 1 passed")

print("""
  INTERVIEW NOTES:
  • Enum.auto() assigns incrementing integers automatically — no magic numbers.
  • Properties (subtotal, total) keep calculation logic with the data.
  • Part 2 adds guarded transitions: you can't SHIP before CONFIRMING.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — State Machine with Valid Transitions
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Transitions must follow a valid flow:
#     PENDING → CONFIRMED or CANCELLED
#     CONFIRMED → SHIPPED or CANCELLED
#     SHIPPED → DELIVERED
#   Any other transition raises an InvalidTransitionError.
#   Implement OrderManager.transition(order, new_status).
#
# KEY IDEA:
#   Define valid transitions as a dict: {current_status → allowed_next}.
#   Check before mutating. This is the State Machine pattern.

VALID_TRANSITIONS = {
    OrderStatus.PENDING:   {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
    OrderStatus.CONFIRMED: {OrderStatus.SHIPPED,   OrderStatus.CANCELLED},
    OrderStatus.SHIPPED:   {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),   # terminal
    OrderStatus.CANCELLED: set(),   # terminal
}


class InvalidTransitionError(Exception):
    pass


class OrderManager:
    def transition(self, order: Order, new_status: OrderStatus):
        allowed = VALID_TRANSITIONS.get(order.status, set())
        if new_status not in allowed:
            raise InvalidTransitionError(
                f"Cannot transition {order.status.name} → {new_status.name}. "
                f"Allowed: {[s.name for s in allowed]}"
            )
        order.status = new_status
        return order


section("PART 2 — State Machine with Valid Transitions")

mgr   = OrderManager()
order = create_order("ORD-002", [OrderItem("laptop", 1, 999.00)])

mgr.transition(order, OrderStatus.CONFIRMED)
print(f"  PENDING → CONFIRMED: {order.status.name}")

mgr.transition(order, OrderStatus.SHIPPED)
print(f"  CONFIRMED → SHIPPED: {order.status.name}")

mgr.transition(order, OrderStatus.DELIVERED)
print(f"  SHIPPED → DELIVERED: {order.status.name}")

try:
    mgr.transition(order, OrderStatus.CANCELLED)   # terminal state
    print("  FAIL: should have raised")
except InvalidTransitionError as e:
    print(f"  Correctly blocked DELIVERED → CANCELLED: {e}")

assert order.status == OrderStatus.DELIVERED
print("  ✓ Part 2 passed")

print("""
  INTERVIEW NOTES:
  • The VALID_TRANSITIONS dict is the "state machine" — it's data, not code.
    Adding a new state just means adding a new key; no if/elif chains needed.
  • Terminal states (DELIVERED, CANCELLED) have empty sets — no transitions out.
  • A common interview follow-up: "Add RETURNED after DELIVERED."
    → Just add DELIVERED: {OrderStatus.RETURNED} to the dict.
  • Part 3 adds inventory management.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Inventory Management
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   An Inventory tracks available stock per product.
#   When an order is CONFIRMED: reserve (deduct) stock.
#   When an order is CANCELLED: release (restore) reserved stock.
#   If stock is insufficient on confirm → raise InsufficientStockError.
#
# KEY IDEA:
#   Stock reservation is tied to order lifecycle transitions.
#   "Reserve on confirm, release on cancel" is a two-phase commitment.

class InsufficientStockError(Exception):
    pass


class Inventory:
    def __init__(self, stock: dict):
        """stock: {product_id: available_quantity}"""
        self._stock    = dict(stock)
        self._reserved = {}   # order_id → {product_id: reserved_qty}

    def reserve(self, order: Order):
        # Check all items can be reserved before committing any
        for item in order.items:
            available = self._stock.get(item.product_id, 0)
            already   = self._reserved.get(order.order_id, {}).get(item.product_id, 0)
            if available - already < item.quantity:
                raise InsufficientStockError(
                    f"Not enough stock for {item.product_id}: "
                    f"need {item.quantity}, have {available}"
                )
        # Commit reservations
        self._reserved[order.order_id] = {}
        for item in order.items:
            self._stock[item.product_id] -= item.quantity
            self._reserved[order.order_id][item.product_id] = item.quantity

    def release(self, order: Order):
        reservation = self._reserved.pop(order.order_id, {})
        for product_id, qty in reservation.items():
            self._stock[product_id] = self._stock.get(product_id, 0) + qty

    def available(self, product_id):
        return self._stock.get(product_id, 0)


class OrderManagerV3(OrderManager):
    def __init__(self, inventory: Inventory):
        self._inventory = inventory

    def transition(self, order: Order, new_status: OrderStatus):
        super().transition(order, new_status)   # guards transitions
        if new_status == OrderStatus.CONFIRMED:
            self._inventory.reserve(order)
        elif new_status == OrderStatus.CANCELLED:
            self._inventory.release(order)
        return order


section("PART 3 — Inventory Management")

inv  = Inventory({"widget": 5, "gadget": 2})
mgr3 = OrderManagerV3(inv)

o1 = create_order("ORD-010", [OrderItem("widget", 3, 10.00)])
o2 = create_order("ORD-011", [OrderItem("widget", 4, 10.00)])   # would exceed stock

mgr3.transition(o1, OrderStatus.CONFIRMED)
print(f"  ORD-010 confirmed. Widget stock: {inv.available('widget')}")

try:
    mgr3.transition(o2, OrderStatus.CONFIRMED)
    print("  FAIL: should have raised")
except InsufficientStockError as e:
    print(f"  ORD-011 rejected: {e}")

mgr3.transition(o1, OrderStatus.CANCELLED)
print(f"  ORD-010 cancelled. Widget stock restored: {inv.available('widget')}")

assert inv.available("widget") == 5   # back to original
print("  ✓ Part 3 passed")

print("""
  INTERVIEW NOTES:
  • "Check then commit" in reserve(): validate ALL items first, then
    deduct. This prevents partial reservations (one item reserved,
    another fails — leaving stock in an inconsistent state).
  • In a distributed system, this requires a database transaction or
    optimistic locking to prevent race conditions.
  • Part 4 adds discount codes.
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Discount Codes (Strategy Pattern)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Apply a discount code to an order before confirming.
#   Discount types:
#     FixedDiscount(amount)       → subtract $amount from total
#     PercentDiscount(pct)        → subtract pct% from total
#   apply_discount(order, code)  → modifies order.discount
#   Invalid codes raise InvalidDiscountError.
#
# KEY IDEA:
#   Strategy pattern: each discount type is a separate class with the
#   same interface (calculate(order) → discount_amount).
#   The discount registry maps code strings to strategies.

class InvalidDiscountError(Exception):
    pass


class FixedDiscount:
    def __init__(self, amount: float):
        self.amount = amount

    def calculate(self, order: Order) -> float:
        return min(self.amount, order.total)   # can't discount below 0


class PercentDiscount:
    def __init__(self, pct: float):
        self.pct = pct

    def calculate(self, order: Order) -> float:
        return order.total * (self.pct / 100)


DISCOUNT_REGISTRY = {
    "SAVE10":   FixedDiscount(10.00),
    "HALF":     PercentDiscount(50),
    "WELCOME":  PercentDiscount(15),
}


def apply_discount(order: Order, code: str):
    strategy = DISCOUNT_REGISTRY.get(code.upper())
    if strategy is None:
        raise InvalidDiscountError(f"Unknown discount code: {code}")
    order.discount = strategy.calculate(order)


section("PART 4 — Discount Codes")

order4 = create_order("ORD-020", [OrderItem("course", 1, 100.00)])
print(f"  Original total: ${order4.total:.2f}")

apply_discount(order4, "SAVE10")
print(f"  After SAVE10 (-$10 fixed): ${order4.total:.2f}")

order5 = create_order("ORD-021", [OrderItem("course", 1, 100.00)])
apply_discount(order5, "HALF")
print(f"  After HALF (-50%): ${order5.total:.2f}")

try:
    apply_discount(order4, "BOGUS")
except InvalidDiscountError as e:
    print(f"  Invalid code correctly rejected: {e}")

assert order4.total == 90.00
assert order5.total == 50.00
print("  ✓ Part 4 passed")

print("""
  INTERVIEW NOTES:
  • Strategy pattern: the caller doesn't know (or care) whether the
    discount is fixed or percent — it just calls calculate().
  • Adding a new discount type (e.g., BuyOneGetOne) only requires writing
    a new class and adding it to the registry — no changes to apply_discount.
  • The FixedDiscount cap (min(amount, total)) prevents negative totals.
  • Part 5 adds an audit log so every state change is recorded.
""")


# ══════════════════════════════════════════════════════════════
# PART 5 — Audit Log and Rollback
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Record every state transition and the time it happened.
#   order.history → list of {from, to, timestamp} dicts.
#   If an order is cancelled after CONFIRMED, the audit log should show
#   both the CONFIRMED→CANCELLED transition AND that stock was released.
#
# KEY IDEA:
#   Append-only event log per order. This is event sourcing:
#   the current state is derived from replaying the event log.

@dataclass
class AuditedOrder(Order):
    history: list = field(default_factory=list)


class OrderManagerV5(OrderManagerV3):
    def transition(self, order: AuditedOrder, new_status: OrderStatus):
        old_status = order.status
        super().transition(order, new_status)   # performs state change + inventory
        order.history.append({
            "from":      old_status.name,
            "to":        new_status.name,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        })
        return order


def create_audited_order(order_id, items):
    return AuditedOrder(order_id=order_id, items=items)


section("PART 5 — Audit Log")

inv5  = Inventory({"book": 10})
mgr5  = OrderManagerV5(inv5)
order = create_audited_order("ORD-030", [OrderItem("book", 2, 15.00)])

mgr5.transition(order, OrderStatus.CONFIRMED)
mgr5.transition(order, OrderStatus.SHIPPED)
mgr5.transition(order, OrderStatus.DELIVERED)

print(f"  Audit log for {order.order_id}:")
for entry in order.history:
    print(f"    {entry['from']:10} → {entry['to']:10}  at {entry['timestamp']}")

assert len(order.history) == 3
assert order.history[0]["from"] == "PENDING"
assert order.history[0]["to"]   == "CONFIRMED"
assert order.history[-1]["to"]  == "DELIVERED"

# Cancellation scenario with inventory rollback
inv5b  = Inventory({"pen": 5})
mgr5b  = OrderManagerV5(inv5b)
order2 = create_audited_order("ORD-031", [OrderItem("pen", 3, 5.00)])
mgr5b.transition(order2, OrderStatus.CONFIRMED)
print(f"\n  Stock after confirm: {inv5b.available('pen')} (deducted 3 from 5)")
mgr5b.transition(order2, OrderStatus.CANCELLED)
print(f"  Stock after cancel:  {inv5b.available('pen')} (restored)")

assert inv5b.available("pen") == 5
print("\n  ✓ Part 5 passed")

print("""
  INTERVIEW NOTES:
  • Append-only audit logs are immutable — never delete entries.
    This is the foundation of event sourcing.
  • "Replaying events" means: start from empty state, apply events
    in order → you get the current state. Useful for debugging and
    time-travel queries ("what was the state at 3pm?").
  • In production, store the audit log in a separate table (append-only)
    linked to order_id. Use database transactions to ensure state change
    and audit entry are atomic.
""")
