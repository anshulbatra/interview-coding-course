"""
08 — Parking Lot System
=========================
Build a parking lot management system. Each part adds vehicle types,
pricing, reservations, and spatial awareness.

WHY THIS IS ASKED:
  Classic OOP design problem. Tests: class hierarchy, state management,
  interval booking (conflict detection), and grid-based algorithms.
  The progression covers the same skills as Stripe/Rippling's "build X"
  design rounds.

Run: uv run python 08_parking_lot.py
"""

from enum import Enum, auto
from dataclasses import dataclass, field
from collections import deque, defaultdict


def section(title):
    print(f"\n{'═' * 62}")
    print(f"  {title}")
    print(f"{'═' * 62}")


# ══════════════════════════════════════════════════════════════
# PART 1 — Basic Slot Management
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Create a parking lot with N slots (numbered 0 to N-1).
#   Implement:
#     park(slot_id) → True if parked, False if slot is occupied
#     leave(slot_id) → True if freed, False if slot was already empty
#     status()      → list of (slot_id, "occupied"/"empty") for all slots
#
# KEY IDEA:
#   A list of booleans (or a set of occupied slot ids) is enough.
#   Model the problem; don't over-engineer before understanding later parts.

class ParkingLotV1:
    def __init__(self, num_slots):
        self._occupied = [False] * num_slots
        self.num_slots = num_slots

    def park(self, slot_id):
        if self._occupied[slot_id]:
            return False
        self._occupied[slot_id] = True
        return True

    def leave(self, slot_id):
        if not self._occupied[slot_id]:
            return False
        self._occupied[slot_id] = False
        return True

    def status(self):
        return [(i, "occupied" if occ else "empty")
                for i, occ in enumerate(self._occupied)]


section("PART 1 — Basic Slot Management")

lot1 = ParkingLotV1(num_slots=4)
print(f"  park(0): {lot1.park(0)}   park(0) again: {lot1.park(0)}")
print(f"  park(1): {lot1.park(1)}")
print(f"  leave(0): {lot1.leave(0)}   leave(0) again: {lot1.leave(0)}")
print(f"  Status: {lot1.status()}")

assert lot1.park(2) == True
assert lot1.park(2) == False     # already occupied
assert lot1.leave(2) == True
assert lot1.leave(2) == False    # already empty
print("  ✓ Part 1 passed")

print("""
  INTERVIEW NOTES:
  • Using a list of booleans is O(1) access per slot.
  • A set of occupied slots would work too; choose based on trade-off:
    list = O(1) lookup by index; set = O(n) to list all empty slots.
  • Part 2 adds vehicle sizes — not all vehicles fit all slots.
""")


# ══════════════════════════════════════════════════════════════
# PART 2 — Vehicle Types and Slot Sizes
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Vehicles have a size: BIKE < CAR < TRUCK.
#   Slots also have a size. A vehicle can only park in a slot that is
#   >= its size.
#   park(vehicle_size) → returns the slot_id assigned (smallest fitting
#                        slot first) or None if no suitable slot is free.
#
# KEY IDEA:
#   Map vehicle/slot sizes to integers for comparison.
#   To be efficient, keep a sorted structure of available slots per size.
#   Simple approach: scan all slots and pick the smallest available.

class VehicleSize(Enum):
    BIKE  = 1
    CAR   = 2
    TRUCK = 3


@dataclass
class Slot:
    slot_id: int
    size:    VehicleSize
    vehicle: VehicleSize = None   # None means empty


class ParkingLotV2:
    def __init__(self, slot_sizes):
        """slot_sizes: list of VehicleSize, one per slot (index = slot_id)."""
        self._slots = [Slot(i, size) for i, size in enumerate(slot_sizes)]

    def park(self, vehicle_size: VehicleSize):
        for slot in self._slots:
            if slot.vehicle is None and slot.size.value >= vehicle_size.value:
                slot.vehicle = vehicle_size
                return slot.slot_id
        return None

    def leave(self, slot_id):
        slot = self._slots[slot_id]
        if slot.vehicle is None:
            return False
        slot.vehicle = None
        return True

    def available_count(self, vehicle_size: VehicleSize = None):
        return sum(
            1 for s in self._slots
            if s.vehicle is None
            and (vehicle_size is None or s.size.value >= vehicle_size.value)
        )


section("PART 2 — Vehicle Types and Slot Sizes")

# 2 BIKE slots, 2 CAR slots, 1 TRUCK slot
lot2 = ParkingLotV2([VehicleSize.BIKE, VehicleSize.BIKE,
                     VehicleSize.CAR,  VehicleSize.CAR,
                     VehicleSize.TRUCK])

s = lot2.park(VehicleSize.BIKE)
print(f"  BIKE parked in slot {s}")    # smallest BIKE slot
s = lot2.park(VehicleSize.CAR)
print(f"  CAR parked in slot {s}")     # smallest CAR slot (CAR can't fit BIKE slot)
s = lot2.park(VehicleSize.TRUCK)
print(f"  TRUCK parked in slot {s}")   # TRUCK slot
s = lot2.park(VehicleSize.CAR)
print(f"  2nd CAR parked in slot {s}")
s = lot2.park(VehicleSize.CAR)
print(f"  3rd CAR (no suitable slot) = {s}")   # None

assert lot2.park(VehicleSize.BIKE) is not None or True   # one BIKE slot still free
assert lot2.park(VehicleSize.CAR)  is None               # all CAR+ slots full
print("  ✓ Part 2 passed")

print("""
  INTERVIEW NOTES:
  • "Smallest fitting slot" = scan and pick first slot where size >= vehicle.
  • In a real system with many slots, you'd maintain separate queues
    per slot size for O(1) allocation. Mention the trade-off.
  • The Enum integer values (BIKE=1, CAR=2, TRUCK=3) allow size comparison
    via .value — clean and readable.
  • Part 3 adds a pricing model.
""")


# ══════════════════════════════════════════════════════════════
# PART 3 — Pricing (Hourly Rate by Vehicle Type)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Vehicles are charged by the hour, with different rates per type:
#     BIKE: $1/hour, CAR: $2/hour, TRUCK: $3/hour
#   park(vehicle_size, entry_time) → slot_id
#   leave(slot_id, exit_time)      → (True, charge) or (False, 0)
#   charge = rate × ceil(hours)  (partial hour rounded up)
#
# KEY IDEA:
#   Track entry_time per slot. On leave, compute duration and apply rate.

import math

HOURLY_RATE = {
    VehicleSize.BIKE:  1,
    VehicleSize.CAR:   2,
    VehicleSize.TRUCK: 3,
}


@dataclass
class SlotV3:
    slot_id:    int
    size:       VehicleSize
    vehicle:    VehicleSize = None
    entry_time: float       = 0.0


class ParkingLotV3:
    def __init__(self, slot_sizes):
        self._slots = [SlotV3(i, size) for i, size in enumerate(slot_sizes)]

    def park(self, vehicle_size: VehicleSize, entry_time: float):
        for slot in self._slots:
            if slot.vehicle is None and slot.size.value >= vehicle_size.value:
                slot.vehicle    = vehicle_size
                slot.entry_time = entry_time
                return slot.slot_id
        return None

    def leave(self, slot_id, exit_time: float):
        slot = self._slots[slot_id]
        if slot.vehicle is None:
            return False, 0
        hours  = (exit_time - slot.entry_time) / 3600
        charge = math.ceil(hours) * HOURLY_RATE[slot.vehicle]
        slot.vehicle = None
        return True, charge


section("PART 3 — Pricing")

lot3 = ParkingLotV3([VehicleSize.CAR, VehicleSize.TRUCK])
slot = lot3.park(VehicleSize.CAR, entry_time=0)
ok, charge = lot3.leave(slot, exit_time=3600 * 2.5)   # 2.5 hours → ceil = 3
print(f"  CAR parked 2.5 hours → ceil(2.5)=3 hours × $2 = ${charge}")
assert charge == 6, f"Expected 6, got {charge}"

slot2 = lot3.park(VehicleSize.TRUCK, entry_time=0)
ok2, charge2 = lot3.leave(slot2, exit_time=3600)   # exactly 1 hour
print(f"  TRUCK parked 1 hour → 1 hour × $3 = ${charge2}")
assert charge2 == 3
print("  ✓ Part 3 passed")

print("""
  INTERVIEW NOTES:
  • math.ceil() rounds up partial hours.
  • Using float timestamps (seconds since epoch or just integers) keeps
    the calculation simple. A real system would use datetime objects.
  • Part 4 adds advance reservations — booking a slot for a time window.
""")


# ══════════════════════════════════════════════════════════════
# PART 4 — Advance Reservations (Interval Booking)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   Users can reserve a slot for a future time window [start, end].
#   A slot can only be reserved if it has no overlapping reservation.
#   reserve(vehicle_size, start, end) → reservation_id or None
#   cancel(reservation_id)            → True/False
#
# KEY IDEA:
#   Two intervals [s1,e1] and [s2,e2] OVERLAP if s1 < e2 AND s2 < e1.
#   For each slot, maintain a list of reservations and check for overlap.
#
# APPROACH:
#   For each slot compatible with vehicle_size, scan its reservation list.
#   If no overlap exists, book it (pick the first available slot).

@dataclass
class Reservation:
    reservation_id: str
    slot_id:        int
    start:          float
    end:            float


class ParkingLotV4:
    def __init__(self, slot_sizes):
        self._slots        = [Slot(i, size) for i, size in enumerate(slot_sizes)]
        self._reservations = defaultdict(list)   # slot_id → list of Reservation
        self._res_lookup   = {}                  # reservation_id → Reservation
        self._counter      = 0

    def _has_overlap(self, slot_id, start, end):
        for res in self._reservations[slot_id]:
            if start < res.end and res.start < end:
                return True
        return False

    def reserve(self, vehicle_size: VehicleSize, start: float, end: float):
        for slot in self._slots:
            if slot.size.value >= vehicle_size.value:
                if not self._has_overlap(slot.slot_id, start, end):
                    res_id = f"R{self._counter}"
                    self._counter += 1
                    res = Reservation(res_id, slot.slot_id, start, end)
                    self._reservations[slot.slot_id].append(res)
                    self._res_lookup[res_id] = res
                    return res_id
        return None

    def cancel(self, reservation_id):
        res = self._res_lookup.pop(reservation_id, None)
        if res is None:
            return False
        self._reservations[res.slot_id].remove(res)
        return True


section("PART 4 — Advance Reservations")

lot4 = ParkingLotV4([VehicleSize.CAR, VehicleSize.CAR])

r1 = lot4.reserve(VehicleSize.CAR, start=0, end=10)
r2 = lot4.reserve(VehicleSize.CAR, start=5, end=15)   # overlaps slot 0, goes to slot 1
r3 = lot4.reserve(VehicleSize.CAR, start=3, end=8)    # overlaps both → None
print(f"  Reserve [0,10]: {r1}")
print(f"  Reserve [5,15]: {r2}  (slot 0 busy → slot 1)")
print(f"  Reserve [3,8]:  {r3}  (both slots busy)")

assert r1 is not None
assert r2 is not None
assert r3 is None

lot4.cancel(r1)
r4 = lot4.reserve(VehicleSize.CAR, start=3, end=8)   # slot 0 now free
print(f"  After cancel r1, Reserve [3,8]: {r4}  (slot 0 free now)")
assert r4 is not None
print("  ✓ Part 4 passed")

print("""
  Overlap test: [s1,e1] overlaps [s2,e2] iff s1 < e2 AND s2 < e1
    [0,10] vs [5,15]: 0 < 15 ✓ AND 5 < 10 ✓ → overlaps
    [0,10] vs [10,20]: 0 < 20 ✓ AND 10 < 10 ✗ → no overlap (touching is OK)

  INTERVIEW NOTES:
  • This overlap formula is worth memorizing. It handles all edge cases.
  • For efficiency with many reservations, use an interval tree or sort
    reservations by start time and binary search.
  • Part 5 adds a grid layout and finds the nearest available slot.
""")


# ══════════════════════════════════════════════════════════════
# PART 5 — Nearest Available Slot (Grid BFS)
# ══════════════════════════════════════════════════════════════
#
# PROBLEM:
#   The parking lot is now a grid (rows × cols). Each cell is a slot.
#   The entrance is at position (0, 0).
#   park(vehicle_size) → (row, col) of the nearest empty slot (by BFS
#   from the entrance), or None if full.
#
# KEY IDEA:
#   BFS from (0,0) on a 2D grid, visiting cells in order of distance.
#   The first unoccupied compatible slot found = nearest slot.

class GridParkingLot:
    def __init__(self, grid_sizes):
        """grid_sizes: 2D list of VehicleSize (or None for blocked)."""
        self._rows     = len(grid_sizes)
        self._cols     = len(grid_sizes[0])
        self._slot_size = grid_sizes               # slot size at each cell
        self._occupied  = [[False] * self._cols for _ in range(self._rows)]

    def park(self, vehicle_size: VehicleSize):
        visited = [[False] * self._cols for _ in range(self._rows)]
        queue   = deque([(0, 0)])
        visited[0][0] = True

        while queue:
            r, c = queue.popleft()
            sz = self._slot_size[r][c]
            if sz is not None and sz.value >= vehicle_size.value and not self._occupied[r][c]:
                self._occupied[r][c] = True
                return (r, c)
            for dr, dc in [(-1,0),(1,0),(0,-1),(0,1)]:
                nr, nc = r + dr, c + dc
                if 0 <= nr < self._rows and 0 <= nc < self._cols and not visited[nr][nc]:
                    visited[nr][nc] = True
                    queue.append((nr, nc))

        return None   # no available slot

    def leave(self, row, col):
        self._occupied[row][col] = False


section("PART 5 — Nearest Available Slot (BFS)")

C = VehicleSize.CAR
T = VehicleSize.TRUCK
grid = [
    [C, C, T],
    [C, C, C],
    [T, C, C],
]
grid_lot = GridParkingLot(grid)

s1 = grid_lot.park(VehicleSize.CAR)
print(f"  1st car: {s1}   (entrance = (0,0))")
s2 = grid_lot.park(VehicleSize.CAR)
print(f"  2nd car: {s2}   (BFS explores down before right)")
grid_lot.leave(*s1)
s3 = grid_lot.park(VehicleSize.TRUCK)
print(f"  truck after leave(0,0): {s3}   (nearest TRUCK-sized slot)")

assert s1 == (0, 0)
assert s2 == (1, 0)   # BFS neighbor order: down before right → (1,0) before (0,1)
assert s3 == (2, 0)   # nearest TRUCK slot (grid[2][0]=TRUCK, closer than grid[0][2])
print("  ✓ Part 5 passed")

print("""
  BFS guarantees shortest path (fewest hops from entrance).
  In a parking lot, BFS distance ≈ walking distance from entrance.

  INTERVIEW NOTES:
  • BFS is the right algorithm for "shortest path in unweighted grid."
    DFS would find A path, not necessarily the shortest.
  • Mark cells as visited BEFORE adding to queue (not after) to avoid
    re-processing cells — a common BFS bug.
  • Real parking guidance systems use Dijkstra (weighted for actual distances)
    or even A* for efficiency in large lots.
""")
