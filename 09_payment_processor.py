"""
09 — Payment Processor
========================
Build a payment system. Each part adds a critical real-world property:
idempotency, retries, refunds, and reliable webhook delivery.

WHY THIS IS ASKED:
  Payment processing is Stripe's core product. These problems directly
  mirror the engineering challenges: deduplication (idempotency keys),
  fault tolerance (retries), ledger accuracy (refunds), and delivery
  guarantees (webhooks).

Run: uv run python 09_payment_processor.py
"""

import time
import uuid
import random
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Optional


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — Basic Payment Processing
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Accept payments and return receipts.
#     charge(amount, currency, description) → receipt dict
#   Keep a transaction log. Allow querying by payment_id.
#
# KEY IDEA:
#   Assign a unique payment_id, store the transaction, return a receipt.
#   This is the minimal "happy path" — Parts 2+ handle edge cases.

@dataclass
class Transaction:
    payment_id:  str
    amount:      float
    currency:    str
    description: str
    status:      str    # "success", "refunded", "partially_refunded"
    refunded:    float = 0.0


class PaymentProcessor:
    def __init__(self):
        self._ledger = {}   # payment_id → Transaction

    def charge(self, amount: float, currency: str, description: str) -> dict:
        payment_id = str(uuid.uuid4())[:8]
        txn = Transaction(payment_id, amount, currency, description, "success")
        self._ledger[payment_id] = txn
        return {
            "payment_id": payment_id,
            "amount":     amount,
            "currency":   currency,
            "status":     "success",
        }

    def get(self, payment_id: str) -> Optional[Transaction]:
        return self._ledger.get(payment_id)


section("PART 1 — Basic Payment Processing")

processor = PaymentProcessor()
receipt = processor.charge(99.99, "USD", "Pro plan subscription")
print(f"  Receipt: {receipt}")
assert receipt["status"] == "success"
assert receipt["amount"] == 99.99
assert processor.get(receipt["payment_id"]) is not None
print("  ✓ Part 1 passed")

print("""
  INTERVIEW NOTES:
  • A real payment ID would be from a payment network (Stripe uses ch_xxx).
    uuid4 gives a good random ID for our purposes.
  • The ledger dict allows O(1) lookup by payment_id.
  • Part 2 adds idempotency keys — the same payment won't be charged twice.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — Idempotency Keys
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Clients pass an optional idempotency_key. If a request is retried
#   with the same key, return the ORIGINAL receipt (don't charge again).
#   If the key is new, process normally and store the result.
#
# KEY IDEA:
#   "Idempotency" means: making the same request twice has the same effect
#   as making it once. This is CRITICAL for payment systems — network
#   timeouts cause clients to retry, and you must not double-charge.
#
# APPROACH:
#   Store (idempotency_key → receipt) separately.
#   On charge: check if key already seen → return cached receipt.

class PaymentProcessorV2(PaymentProcessor):
    def __init__(self):
        super().__init__()
        self._idempotency = {}   # idempotency_key → receipt

    def charge(self, amount: float, currency: str, description: str,
               idempotency_key: str = None) -> dict:
        if idempotency_key and idempotency_key in self._idempotency:
            # Duplicate request — return original result
            return {**self._idempotency[idempotency_key], "duplicate": True}

        receipt = super().charge(amount, currency, description)

        if idempotency_key:
            self._idempotency[idempotency_key] = receipt

        return receipt


section("PART 2 — Idempotency Keys")

p2 = PaymentProcessorV2()
idem_key = "order-42-payment"

receipt1 = p2.charge(50.00, "USD", "Order #42", idempotency_key=idem_key)
receipt2 = p2.charge(50.00, "USD", "Order #42", idempotency_key=idem_key)  # retry
receipt3 = p2.charge(50.00, "USD", "Order #42", idempotency_key=idem_key)  # retry again

print(f"  1st charge: payment_id={receipt1['payment_id']}")
print(f"  2nd charge: payment_id={receipt2['payment_id']}  duplicate={receipt2.get('duplicate')}")
print(f"  3rd charge: payment_id={receipt3['payment_id']}  duplicate={receipt3.get('duplicate')}")

assert receipt1["payment_id"] == receipt2["payment_id"] == receipt3["payment_id"]
assert receipt2.get("duplicate") == True
assert receipt3.get("duplicate") == True

# New key = new charge
receipt4 = p2.charge(50.00, "USD", "Order #43", idempotency_key="order-43-payment")
assert receipt4["payment_id"] != receipt1["payment_id"]
print("  ✓ Part 2 passed")

print("""
  INTERVIEW NOTES:
  • Idempotency keys are a standard API pattern at Stripe, Braintree,
    and PayPal. Clients generate a UUID per intended operation and include
    it in the request header (Idempotency-Key: <uuid>).
  • The key must be stored durably (database, Redis) — in-memory dict
    is lost on server restart. A real system would use a Redis key with TTL.
  • Scope: keys are unique per customer+endpoint (to prevent accidental
    cross-customer deduplication). We simplify this here.
  • Part 3 adds retry logic for when the payment network itself fails.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Retry with Exponential Backoff
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   The payment network can fail with a transient error. Retry up to
#   max_retries times with exponential backoff. Return the result or
#   raise if all retries are exhausted.
#
# KEY IDEA:
#   This is the retry pattern from Problem 07, adapted for payments.
#   Idempotency keys are ESSENTIAL here — without them, retries would
#   create duplicate charges.
#
# APPROACH:
#   Generate an idempotency_key before the first attempt.
#   Retry with the SAME key on each attempt.

class NetworkError(Exception):
    pass


def charge_with_retry(processor: PaymentProcessorV2, amount, currency, description,
                      max_retries=3, base_delay=0.01):
    idem_key = str(uuid.uuid4())   # fixed per operation — same key on all retries

    for attempt in range(max_retries + 1):
        try:
            return processor.charge(amount, currency, description,
                                    idempotency_key=idem_key)
        except NetworkError as e:
            if attempt == max_retries:
                raise
            delay = base_delay * (2 ** attempt)
            time.sleep(delay)

    raise NetworkError("Should never reach here")


section("PART 3 — Retry with Exponential Backoff")

p3 = PaymentProcessorV2()
fail_count = [0]

original_charge = p3.charge.__func__

def flaky_charge(self, amount, currency, description, idempotency_key=None):
    fail_count[0] += 1
    if fail_count[0] <= 2:
        raise NetworkError("gateway timeout")
    return original_charge(self, amount, currency, description, idempotency_key)

import types
p3.charge = types.MethodType(flaky_charge, p3)

receipt = charge_with_retry(p3, 100.00, "USD", "retry test", max_retries=3)
print(f"  Succeeded after {fail_count[0]} attempts: {receipt['payment_id']}")
assert receipt["status"] == "success"
assert fail_count[0] == 3   # failed twice, succeeded on 3rd

print("  ✓ Part 3 passed")

print("""
  INTERVIEW NOTES:
  • The idempotency_key is created ONCE before the retry loop.
    If the first call succeeds and the response is lost in transit,
    the retry returns the SAME payment (no duplicate charge).
  • Exponential backoff with jitter: delay = base * 2^n + rand(0, base)
    prevents "thundering herd" when many clients retry simultaneously.
  • Don't retry non-transient errors (e.g., "card declined", "invalid amount").
    Only retry network/timeout errors.
  • Part 4 adds refunds.
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Refunds (Full and Partial)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   refund(payment_id, amount=None):
#     If amount is None → full refund.
#     If amount is given → partial refund (can be called multiple times).
#     Total refunded cannot exceed original amount.
#     Return (success: bool, refunded_amount: float, message: str).
#
# KEY IDEA:
#   A refund is a new ledger entry linked to the original payment.
#   Track how much has already been refunded to prevent over-refunding.

class PaymentProcessorV4(PaymentProcessorV2):
    def refund(self, payment_id: str, amount: float = None) -> dict:
        txn = self.get(payment_id)
        if txn is None:
            return {"success": False, "message": "Payment not found"}
        if txn.status == "refunded":
            return {"success": False, "message": "Already fully refunded"}

        max_refundable = txn.amount - txn.refunded
        refund_amount  = amount if amount is not None else max_refundable

        if refund_amount <= 0:
            return {"success": False, "message": "Refund amount must be positive"}
        if refund_amount > max_refundable:
            return {"success": False,
                    "message": f"Cannot refund {refund_amount}: only {max_refundable} refundable"}

        txn.refunded += refund_amount
        txn.status = "refunded" if txn.refunded >= txn.amount else "partially_refunded"

        return {
            "success": True,
            "refunded": refund_amount,
            "total_refunded": txn.refunded,
            "remaining": txn.amount - txn.refunded,
            "status": txn.status,
        }


section("PART 4 — Refunds")

p4 = PaymentProcessorV4()
receipt = p4.charge(100.00, "USD", "Conference ticket")
pid = receipt["payment_id"]

r1 = p4.refund(pid, amount=30.00)
print(f"  Partial refund $30: {r1}")

r2 = p4.refund(pid, amount=80.00)   # only 70 left → should fail
print(f"  Over-refund $80: {r2}")

r3 = p4.refund(pid)   # full remaining (70)
print(f"  Full remaining refund: {r3}")

r4 = p4.refund(pid)   # already fully refunded
print(f"  Already refunded: {r4}")

assert r1["success"] == True  and r1["refunded"] == 30
assert r2["success"] == False
assert r3["success"] == True  and r3["total_refunded"] == 100
assert r4["success"] == False
print("  ✓ Part 4 passed")

print("""
  INTERVIEW NOTES:
  • Each refund call updates txn.refunded and txn.status in-place.
  • "Remaining refundable" = original_amount - total_refunded_so_far.
  • In production, each refund creates a separate ledger entry (re_xxx in Stripe)
    linked to the original charge, for auditability.
  • Part 5 adds webhook delivery with at-least-once guarantees.
""")


# ══════════════════════════════════════════════════════════════
# PART 5 — Webhook Delivery (At-Least-Once)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   When a payment succeeds, deliver a webhook to a registered endpoint.
#   Requirements:
#     • At-least-once delivery: retry on failure until ack received.
#     • Max retries: 3. After that, mark the webhook as "failed".
#     • Return delivery status.
#
# KEY IDEA:
#   A webhook delivery queue: events are enqueued, a delivery loop
#   attempts to call the endpoint. On failure, re-queue with a retry count.
#
# APPROACH:
#   simulate delivery with a callback function.
#   WebhookDelivery.deliver() tries the callback, retries on exception.

@dataclass
class WebhookEvent:
    event_id:    str
    payload:     dict
    endpoint:    str    # target URL (simulated as a callable key)
    retries:     int = 0
    max_retries: int = 3


class WebhookDelivery:
    def __init__(self, endpoints: dict):
        """endpoints: {name: callable} — simulated HTTP endpoints."""
        self._endpoints = endpoints
        self._queue     = deque()
        self._results   = []

    def enqueue(self, event_id: str, payload: dict, endpoint: str):
        self._queue.append(WebhookEvent(event_id, payload, endpoint))

    def process_all(self, base_delay=0.005):
        while self._queue:
            event = self._queue.popleft()
            fn    = self._endpoints.get(event.endpoint)
            if fn is None:
                self._results.append({"event_id": event.event_id, "status": "no_endpoint"})
                continue
            try:
                fn(event.payload)
                self._results.append({"event_id": event.event_id, "status": "delivered",
                                       "attempts": event.retries + 1})
            except Exception as e:
                if event.retries < event.max_retries:
                    event.retries += 1
                    self._queue.append(event)   # re-queue for retry
                    time.sleep(base_delay * (2 ** event.retries))
                else:
                    self._results.append({"event_id": event.event_id, "status": "failed",
                                           "attempts": event.retries + 1, "error": str(e)})
        return self._results


section("PART 5 — Webhook Delivery (At-Least-Once)")

attempt_tracker = defaultdict(int)

def flaky_endpoint(payload):
    attempt_tracker[payload["event_id"]] += 1
    if attempt_tracker[payload["event_id"]] < 3:
        raise ConnectionError("endpoint unreachable")

def reliable_endpoint(payload):
    pass   # always succeeds

webhook = WebhookDelivery({"flaky": flaky_endpoint, "reliable": reliable_endpoint})
webhook.enqueue("evt_001", {"event_id": "evt_001", "type": "payment.success"}, "flaky")
webhook.enqueue("evt_002", {"event_id": "evt_002", "type": "refund.created"},  "reliable")
webhook.enqueue("evt_003", {"event_id": "evt_003", "type": "payment.failed"},  "dead_endpoint")

results = webhook.process_all()
for r in results:
    print(f"  {r}")

flaky_res   = next(r for r in results if r["event_id"] == "evt_001")
reliable_res = next(r for r in results if r["event_id"] == "evt_002")
dead_res    = next(r for r in results if r["event_id"] == "evt_003")

assert flaky_res["status"]    == "delivered"
assert flaky_res["attempts"]  == 3   # failed twice, delivered on 3rd
assert reliable_res["status"] == "delivered"
assert dead_res["status"]     == "no_endpoint"
print("  ✓ Part 5 passed")

print("""
  INTERVIEW NOTES:
  • "At-least-once" means we might deliver more than once (if ack is lost).
    The receiver must be idempotent — use the event_id to deduplicate.
  • "Exactly-once" requires the receiver to participate (transactional outbox
    pattern or distributed transactions). Much harder to implement.
  • In production, webhook queues use durable message brokers (SQS, Kafka)
    so events survive server restarts.
  • Stripe's actual webhook system: exponential backoff, up to 3 days of
    retries, and a dashboard to manually resend failed webhooks.
""")
